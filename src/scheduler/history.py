"""Keeps a local copy of how past posts did, for the timing model."""

from typing import Callable

from bluesky_client.get_author_feed import get_author_feed
from scheduler.publisher import Bluesky
from scheduler.store import Store

REFRESH_EVERY = 86400
RETRY_AFTER = 3600


class HistoryRefresher:
    def __init__(self, store: Store, connect: Callable[[], Bluesky]):
        self.store = store
        self.connect = connect
        self.next_try_at = 0

    def tick(self, now: int) -> None:
        """Refresh once a day. If Bluesky can't be reached, the last copy stays in use."""
        refreshed_at = int(self.store.status("history_refreshed_at") or 0)
        if now < self.next_try_at or now < refreshed_at + REFRESH_EVERY:
            return
        self.next_try_at = now + RETRY_AFTER
        try:
            client = self.connect().client
            feed = get_author_feed(client, client.me.did, limit=100)
            handle = client.me.handle
        except Exception as e:
            print(f"Couldn't refresh past likes: {e!r}")
            return
        self.store.replace_history(
            [
                {
                    "uri": post.uri,
                    "posted_at": int(post.indexed_at.timestamp()),
                    "video": post.embed.embed_type == "video",
                    "likes": post.like_count,
                }
                for post in feed
                # The feed also holds reposts of other people's posts.
                if post.author.handle == handle
            ]
        )
        self.store.set_status("history_refreshed_at", str(now))
