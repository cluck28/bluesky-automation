import io
import re

import pytest
from atproto_client import exceptions
from atproto_client.request import Response
from PIL import Image

from scheduler.publisher import Publisher, build_text, new_rkey, prepare_image

MIN, HOUR, DAY = 60, 3600, 86400
T = 1_800_000_000


class FakeBluesky:
    def __init__(self):
        self.live = {}
        self.sent = []
        self.errors = []
        self.lose_reply = False

    def find(self, rkey):
        return f"at://{rkey}" if rkey in self.live else None

    def send(self, rkey, caption, image, width, height):
        if self.errors:
            raise self.errors.pop(0)
        self.sent.append(caption)
        self.live[rkey] = caption
        if self.lose_reply:
            self.lose_reply = False
            raise exceptions.InvokeTimeoutError()
        return f"at://{rkey}"


@pytest.fixture
def bluesky():
    return FakeBluesky()


@pytest.fixture
def publisher(store, tmp_path, bluesky):
    Image.new("RGB", (40, 30)).save(tmp_path / "a.jpg")
    return Publisher(store, str(tmp_path), lambda: bluesky)


def run(publisher, start, minutes):
    for minute in range(minutes):
        publisher.tick(start + minute * MIN)


def test_two_due_posts_each_go_out_once(store, publisher, bluesky):
    store.add_post("a.jpg", "one")
    store.add_post("a.jpg", "two")
    store.add_week("w", [(T, None), (T + MIN, None)])
    run(publisher, T, 200)
    assert bluesky.sent == ["one", "two"]
    assert len(store.posts("posted")) == 2


def test_nothing_is_sent_early(store, publisher, bluesky):
    store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None)])
    publisher.tick(T - 1)
    assert bluesky.sent == []


def test_missing_caption_blocks_nothing(store, publisher, bluesky):
    store.add_post("a.jpg", "")
    store.add_post("a.jpg", "ready")
    store.add_week("w", [(T, None)])
    publisher.tick(T)
    assert bluesky.sent == ["ready"]
    assert len(store.posts("draft")) == 1


def test_lost_reply_does_not_repost(store, publisher, bluesky):
    store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None)])
    bluesky.lose_reply = True
    run(publisher, T, 100)
    assert bluesky.sent == ["one"]
    assert store.posts("posted")[0]["uri"].startswith("at://")


def test_crash_after_sending_does_not_repost(store, publisher, bluesky, monkeypatch):
    store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None)])

    def crash(*args):
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(store, "mark_posted", crash)
        with pytest.raises(KeyboardInterrupt):
            publisher.tick(T)
    run(publisher, T + MIN, 100)
    assert bluesky.sent == ["one"]
    assert len(store.posts("posted")) == 1


def test_temporary_errors_retry_then_fail(store, publisher, bluesky, monkeypatch):
    post = store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None)])
    tries = []

    def send(*args):
        tries.append(now // MIN - T // MIN)
        raise exceptions.NetworkError()

    monkeypatch.setattr(bluesky, "send", send)
    for minute in range(170):
        now = T + minute * MIN
        publisher.tick(now)
    assert tries == [0, 5, 20, 65]
    assert store.get(post)["state"] == "failed"
    assert store.get(post)["error"] == "Couldn't reach Bluesky"


def test_failed_post_that_did_go_out_is_not_reposted_by_retry(
    store, publisher, bluesky
):
    post = store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None), (T + DAY, None)])
    bluesky.lose_reply = True
    publisher.tick(T)
    store.mark_failed(post, "gave up")
    store.retry(post)
    publisher.tick(T + DAY)
    assert bluesky.sent == ["one"]
    assert store.get(post)["state"] == "posted"


@pytest.mark.parametrize("status, state", [(429, "publishing"), (500, "publishing")])
def test_rate_limit_and_outage_are_temporary(store, publisher, bluesky, status, state):
    post = store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None)])
    bluesky.errors = [exceptions.RequestException(Response(False, status, None, {}))]
    publisher.tick(T)
    assert store.get(post)["state"] == state
    publisher.tick(T + 5 * MIN)
    assert store.get(post)["state"] == "posted"


def test_bad_photos_fail_at_once_and_next_post_goes_out(
    store, publisher, bluesky, tmp_path
):
    (tmp_path / "bad.jpg").write_bytes(b"not a photo")
    missing = store.add_post("gone.jpg", "x")
    bad = store.add_post("bad.jpg", "y")
    store.add_post("a.jpg", "good")
    store.add_week("w", [(T, None), (T + DAY, None), (T + 2 * DAY, None)])
    for day in range(3):
        publisher.tick(T + day * DAY)
    assert store.get(missing)["error"] == "The photo file is missing"
    assert store.get(bad)["error"] == "The photo can't be read"
    assert bluesky.sent == ["good"]


def test_login_failure_keeps_post_queued_and_backs_off(store, publisher, bluesky):
    store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None)])
    logins = []

    def rejected():
        logins.append(1)
        raise exceptions.UnauthorizedError()

    publisher.connect = rejected
    run(publisher, T, 25)
    assert len(logins) == 3
    assert "rejected the login" in store.status("problem")
    assert len(store.posts("queued")) == 1
    publisher.connect = lambda: bluesky
    run(publisher, T + 25 * MIN, 10)
    assert bluesky.sent == ["one"]
    assert store.status("problem") is None


def test_downtime_causes_no_burst(store, publisher, bluesky):
    for caption in ("one", "two", "three"):
        store.add_post("a.jpg", caption)
    store.add_week(
        "w", [(T, None), (T + 2 * DAY, None), (T + 4 * DAY, None), (T + 6 * DAY, None)]
    )
    back = T + 4 * DAY + HOUR  # two slots long gone, one an hour late
    run(publisher, back, 120)
    assert bluesky.sent == ["one"]
    publisher.tick(T + 6 * DAY)
    assert bluesky.sent == ["one", "two"]


def test_stuck_retry_goes_back_to_the_queue(store, publisher, bluesky):
    post = store.add_post("a.jpg", "one")
    store.add_week("w", [(T, None), (T + 2 * DAY, None)])
    bluesky.errors = [exceptions.NetworkError()]
    publisher.tick(T)
    publisher.tick(T + DAY)  # the server was off in between
    assert store.get(post)["state"] == "queued" and bluesky.sent == []
    publisher.tick(T + 2 * DAY)
    assert bluesky.sent == ["one"]


def test_empty_slot_is_not_filled_late(store, publisher, bluesky):
    store.add_week("w", [(T, None)])
    publisher.tick(T)
    store.add_post("a.jpg", "uploaded just after")
    run(publisher, T + MIN, 60)
    assert bluesky.sent == []


def test_only_the_hashtag_itself_is_linked():
    text = build_text("Café #cat and #dog_1!")
    assert text.build_text() == "Café #cat and #dog_1!"
    raw = "Café #cat and #dog_1!".encode()
    linked = [
        (raw[f.index.byte_start : f.index.byte_end].decode(), f.features[0].tag)
        for f in text.build_facets()
    ]
    assert linked == [("#cat", "cat"), ("#dog_1", "dog_1")]


def test_rkey_is_a_valid_tid():
    keys = [new_rkey() for _ in range(50)]
    for key in keys:
        assert re.fullmatch(r"[234567abcdefghij][234567a-z]{12}", key)
    assert len(set(keys)) == 50


def test_photo_is_turned_upright_and_fits_the_limit():
    image = Image.effect_noise((900, 600), 100)
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated 90 degrees
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif, quality=95)
    data, width, height = prepare_image(buffer.getvalue(), size_limit=150_000)
    assert len(data) <= 150_000 and height > width
    assert Image.open(io.BytesIO(data)).size == (width, height)
