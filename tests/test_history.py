from datetime import datetime, timezone
from types import SimpleNamespace as NS

import scheduler.history as history_module
from scheduler.history import HistoryRefresher

HOUR, DAY = 3600, 86400
T = 1_800_000_000


def post(uri, handle="me", kind="images", likes=3):
    return NS(
        uri=uri,
        author=NS(handle=handle),
        indexed_at=datetime.fromtimestamp(T, timezone.utc),
        embed=NS(embed_type=kind),
        like_count=likes,
    )


def test_daily_refresh_keeps_last_copy_when_bluesky_is_down(store, monkeypatch):
    logins = []
    down = False

    def connect():
        logins.append(1)
        if down:
            raise ConnectionError
        return NS(client=NS(me=NS(did="did", handle="me")))

    feed = [post("a"), post("b", kind="video"), post("c", handle="someone else")]
    monkeypatch.setattr(history_module, "get_author_feed", lambda *a, **k: feed)
    refresher = HistoryRefresher(store, connect)
    refresher.tick(T)
    refresher.tick(T + HOUR)
    saved = store.history()
    assert saved == [
        {"uri": "a", "posted_at": T, "video": 0, "likes": 3},
        {"uri": "b", "posted_at": T, "video": 1, "likes": 3},
    ]
    assert len(logins) == 1

    down = True
    for minute in range(120):
        refresher.tick(T + DAY + minute * 60)
    assert len(logins) == 3  # once an hour, not once a minute
    assert store.history() == saved

    down = False
    feed.append(post("d"))
    refresher.tick(T + DAY + 2 * HOUR)
    assert len(store.history()) == 3
