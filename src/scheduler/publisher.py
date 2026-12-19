"""Publishes due posts, each at most once."""

import io
import os
import random
import re
import time
from typing import Callable, Optional, Tuple

from atproto import Client, client_utils, models
from atproto_client import exceptions
from PIL import Image, ImageOps

from scheduler.store import Store

COLLECTION = "app.bsky.feed.post"
MINUTE = 60
# Waits after the first, second and third attempts. The fourth is the last.
RETRY_WAITS = [5 * MINUTE, 15 * MINUTE, 45 * MINUTE]
MAX_ATTEMPTS = len(RETRY_WAITS) + 1
LATE_LIMIT = 180 * MINUTE
LOGIN_RETRY = 10 * MINUTE

_TID_ALPHABET = "234567abcdefghijklmnopqrstuvwxyz"


class PermanentError(Exception):
    """Trying again can't help."""


def new_rkey() -> str:
    """A Bluesky post ID (TID): microseconds, then 10 random bits, in sortable base32."""
    value = (time.time_ns() // 1000) << 10 | random.getrandbits(10)
    return "".join(_TID_ALPHABET[value >> shift & 31] for shift in range(60, -1, -5))


def build_text(caption: str) -> client_utils.TextBuilder:
    """Caption with each #hashtag as a link."""
    text = client_utils.TextBuilder()
    for i, part in enumerate(re.split(r"(#\w+)", caption)):
        if i % 2:
            text.tag(part, part[1:])
        elif part:
            text.text(part)
    return text


def prepare_image(
    image_data: bytes, size_limit: int = 976_560
) -> Tuple[bytes, int, int]:
    """Turn the photo upright and shrink it until Bluesky accepts its size."""
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(image_data))).convert("RGB")
    quality = 95
    while True:
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        width, height = image.size
        if buffer.tell() <= size_limit or (quality <= 40 and width < 500):
            return buffer.getvalue(), width, height
        if quality > 40:
            quality -= 5
        else:
            image = image.resize(
                (int(width * 0.9), int(height * 0.9)), Image.Resampling.LANCZOS
            )
            quality = 90


class Bluesky:
    def __init__(self, handle: str, password: str):
        self.client = Client()
        self.client.login(handle, password)

    def find(self, rkey: str) -> Optional[str]:
        """The address of our post with this ID, or None if it doesn't exist."""
        try:
            return self.client.com.atproto.repo.get_record(
                models.ComAtprotoRepoGetRecord.Params(
                    repo=self.client.me.did, collection=COLLECTION, rkey=rkey
                )
            ).uri
        except exceptions.BadRequestError as e:
            if getattr(e.response.content, "error", None) == "RecordNotFound":
                return None
            raise

    def send(
        self, rkey: str, caption: str, image: bytes, width: int, height: int
    ) -> str:
        text = build_text(caption)
        embed = models.AppBskyEmbedImages.Main(
            images=[
                models.AppBskyEmbedImages.Image(
                    alt="",
                    image=self.client.upload_blob(image).blob,
                    aspect_ratio=models.AppBskyEmbedDefs.AspectRatio(
                        width=width, height=height
                    ),
                )
            ]
        )
        record = models.AppBskyFeedPost.Record(
            created_at=self.client.get_current_time_iso(),
            text=text.build_text(),
            facets=text.build_facets(),
            embed=embed,
            langs=["en"],
        )
        return self.client.com.atproto.repo.create_record(
            models.ComAtprotoRepoCreateRecord.Data(
                repo=self.client.me.did,
                collection=COLLECTION,
                rkey=rkey,
                record=record,
            )
        ).uri


def is_permanent(error: Exception) -> bool:
    if isinstance(error, (PermanentError, exceptions.BadRequestError)):
        return True
    if isinstance(error, exceptions.RequestException) and error.response:
        status = error.response.status_code
        return 400 <= status < 500 and status != 429
    return False


class Publisher:
    def __init__(self, store: Store, media_root: str, connect: Callable[[], Bluesky]):
        self.store = store
        self.media_root = media_root
        self.connect = connect
        self.next_login_at = 0

    def tick(self, now: int) -> None:
        """Do whatever is due. Publishes at most one post."""
        for at in self.store.open_slots():
            if at < now - LATE_LIMIT:
                print(f"Skipped a slot that was over {LATE_LIMIT // 3600} hours late")
                self.store.miss_slot(at)

        retries = [
            post
            for post in self.store.posts("publishing")
            if post["next_attempt_at"] <= now
        ]
        due = [at for at in self.store.open_slots() if at <= now]
        if due and not self.store.posts("queued"):
            for at in due:
                self.store.miss_slot(at)
            due = []
        if not retries and not due:
            return

        bluesky = self._login(now)
        if not bluesky:
            return
        if retries:
            self._retry(bluesky, retries[0], now)
            return
        before = self.store.claim(due[0], new_rkey(), now, RETRY_WAITS[0])
        if before:
            self._attempt(bluesky, before["id"], now, check_first=bool(before["rkey"]))

    def _login(self, now: int) -> Optional[Bluesky]:
        if now < self.next_login_at:
            return None
        try:
            bluesky = self.connect()
        except Exception as e:
            print(f"Bluesky login failed: {e!r}")
            self.next_login_at = now + LOGIN_RETRY
            rejected = isinstance(
                e, (exceptions.UnauthorizedError, exceptions.BadRequestError)
            )
            self.store.set_status(
                "problem",
                (
                    "Bluesky rejected the login. Check the username and app password."
                    if rejected
                    else "Can't reach Bluesky. Trying again every 10 minutes."
                ),
            )
            return None
        self.store.set_status("problem", None)
        return bluesky

    def _retry(self, bluesky: Bluesky, post: dict, now: int) -> None:
        try:
            uri = bluesky.find(post["rkey"])
        except Exception as e:
            self._give_up_or_wait(post, e, now)
            return
        if uri:
            self._posted(post["id"], uri, now)
        elif post["slot_at"] < now - LATE_LIMIT:
            self.store.requeue(post["id"])
        elif post["attempts"] >= MAX_ATTEMPTS:
            self.store.mark_failed(post["id"], post["error"] or "Publishing stopped")
        else:
            self.store.count_attempt(post["id"], now + self._wait(post["attempts"] + 1))
            self._attempt(bluesky, post["id"], now, check_first=False)

    def _give_up_or_wait(self, post: dict, error: Exception, now: int) -> None:
        """Couldn't tell whether an earlier attempt worked, so don't send again yet."""
        if post["attempts"] >= MAX_ATTEMPTS:
            self.store.mark_failed(post["id"], describe(error))
        else:
            self.store.count_attempt(post["id"], now + self._wait(post["attempts"] + 1))
            self.store.note_error(post["id"], describe(error))

    @staticmethod
    def _wait(attempts: int) -> int:
        return RETRY_WAITS[min(attempts, len(RETRY_WAITS)) - 1]

    def _attempt(
        self, bluesky: Bluesky, post_id: int, now: int, check_first: bool
    ) -> None:
        post = self.store.get(post_id)
        try:
            uri = bluesky.find(post["rkey"]) if check_first else None
            if not uri:
                image, width, height = self._load_image(post["path"])
                uri = bluesky.send(post["rkey"], post["caption"], image, width, height)
        except Exception as e:
            print(f"Publishing post {post_id} failed: {e!r}")
            if is_permanent(e) or post["attempts"] >= MAX_ATTEMPTS:
                self.store.mark_failed(post_id, describe(e))
            else:
                self.store.note_error(post_id, describe(e))
            return
        self._posted(post_id, uri, now)

    def _posted(self, post_id: int, uri: str, now: int) -> None:
        self.store.mark_posted(post_id, uri, now)
        print(f"Published post {post_id}: {uri}")

    def _load_image(self, path: str) -> Tuple[bytes, int, int]:
        try:
            with open(os.path.join(self.media_root, path), "rb") as f:
                return prepare_image(f.read())
        except FileNotFoundError as e:
            raise PermanentError("The photo file is missing") from e
        except (OSError, Image.DecompressionBombError) as e:
            raise PermanentError("The photo can't be read") from e


def describe(error: Exception) -> str:
    """A short reason to show on the Schedule page."""
    if isinstance(error, PermanentError):
        return str(error)
    response = getattr(error, "response", None)
    message = getattr(getattr(response, "content", None), "message", None)
    if message:
        return f"Bluesky said: {message}"
    if isinstance(error, exceptions.NetworkError):
        return "Couldn't reach Bluesky"
    return f"Unexpected error ({type(error).__name__})"
