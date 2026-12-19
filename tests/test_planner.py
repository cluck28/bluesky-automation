import random
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from scheduler.planner import (
    ensure_slots,
    min_day_gap,
    monday_of,
    plan_week,
    queue_view,
)

TZ = ZoneInfo("America/Toronto")


def ts(*args):
    return int(datetime(*args, tzinfo=TZ).timestamp())


def local(at):
    return datetime.fromtimestamp(at, TZ)


@pytest.mark.parametrize("per_week", range(1, 8))
def test_weeks_are_full_spaced_and_within_hours(per_week):
    rng = random.Random(per_week)
    last = None
    # A year, so it includes both clock changes.
    for week in range(52):
        monday = date(2027, 1, 4) + timedelta(days=7 * week)
        now = datetime(2027, 1, 1, tzinfo=TZ)
        times = [local(t) for t in plan_week(monday, last, now, per_week, rng)]
        assert len(times) == per_week
        for t in times:
            assert 6 <= t.hour < 14
            assert monday_of(t.date()) == monday
            if last:
                assert (t.date() - last).days >= min_day_gap(per_week)
            last = t.date()


def test_partial_week_only_uses_the_future():
    for seed in range(50):
        # Saturday 11:30: only Saturday's 12:00 block or Sunday is left.
        now = datetime(2026, 12, 19, 11, 30, tzinfo=TZ)
        times = plan_week(date(2026, 12, 14), None, now, rng=random.Random(seed))
        assert len(times) == 1 and times[0] > now.timestamp()
    now = datetime(2026, 12, 20, 15, 0, tzinfo=TZ)
    assert plan_week(date(2026, 12, 14), None, now) == []


def test_slots_never_move(store):
    monday = ts(2026, 12, 21, 0, 0)
    ensure_slots(store, monday, TZ)
    before = store.open_slots()
    assert len(before) == 6
    a = store.add_post("a.jpg", "a")
    b = store.add_post("b.jpg", "b")
    store.set_caption(a, "edited")
    store.reorder([b, a])
    ensure_slots(store, monday + 3600, TZ)
    assert store.open_slots() == before
    ensure_slots(store, monday + 7 * 86400, TZ)
    after = store.open_slots()
    assert after[:6] == before and len(after) == 9
    gap = local(after[6]).date() - local(after[5]).date()
    assert gap.days >= 2


def test_view_matches_posts_to_slots(store):
    now = ts(2026, 12, 21, 0, 0)
    store.add_slots("2026-12-21", [ts(2026, 12, 21, 8, 5), ts(2026, 12, 23, 13, 40)])
    store.add_post("a.jpg", "a")
    view = queue_view(store, now, TZ)
    assert [p["when"] for p in view["queued"]] == ["Mon 21 Dec, 8:05"]
    assert view["empty_slots"] == ["Wed 23 Dec, 13:40"]
    for n in range(5):
        store.add_post("b.jpg", str(n))
    view = queue_view(store, now, TZ)
    assert view["empty_slots"] == []
    assert [p["when"] for p in view["queued"]][1:] == [
        "Wed 23 Dec, 13:40",
        "Week of 28 Dec",
        "Week of 28 Dec",
        "Week of 28 Dec",
        "Week of 4 Jan",
    ]


def test_view_before_any_slots_are_picked(store):
    store.add_post("a.jpg", "a")
    view = queue_view(store, ts(2026, 12, 23, 9, 0), TZ)
    assert view["queued"][0]["when"] == "Week of 21 Dec"
