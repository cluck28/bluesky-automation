import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from scheduler.planner import (
    Settings,
    change_settings,
    ensure_slots,
    load_settings,
    min_day_gap,
    monday_of,
    plan_week,
    queue_view,
)
from scheduler.store import Store
from scheduler.timing import TimingModel

TZ = ZoneInfo("America/Toronto")
DAY = 86400
NO_HISTORY = TimingModel([], 0, TZ)


def ts(*args):
    return int(datetime(*args, tzinfo=TZ).timestamp())


def local(at):
    return datetime.fromtimestamp(at, TZ)


@pytest.mark.parametrize("per_week", range(1, 8))
def test_weeks_are_full_spaced_and_within_hours(per_week):
    rng = np.random.default_rng(per_week)
    settings = Settings(per_week, 8, 22)
    last = None
    # A year, so it includes both clock changes.
    for week in range(52):
        monday = date(2027, 1, 4) + timedelta(days=7 * week)
        now = datetime(2027, 1, 1, tzinfo=TZ)
        slots = plan_week(monday, last, now, per_week, settings, NO_HISTORY, rng)
        assert len(slots) == per_week
        for t in (local(at) for at, _ in slots):
            assert 8 <= t.hour < 22
            assert monday_of(t.date()) == monday
            if last:
                assert (t.date() - last).days >= min_day_gap(per_week)
            last = t.date()


def test_partial_week_only_uses_the_future():
    week = date(2026, 12, 14)
    for seed in range(50):
        # Saturday 11:30: only Saturday's 12:00 block or Sunday is left.
        now = datetime(2026, 12, 19, 11, 30, tzinfo=TZ)
        rng = np.random.default_rng(seed)
        slots = plan_week(week, None, now, 3, Settings(), NO_HISTORY, rng)
        assert len(slots) == 1 and slots[0][0] > now.timestamp()
    now = datetime(2026, 12, 20, 15, 0, tzinfo=TZ)
    assert plan_week(week, None, now, 3, Settings(), NO_HISTORY, rng) == []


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
    ensure_slots(store, monday + 7 * DAY, TZ)
    after = store.open_slots()
    assert after[:6] == before and len(after) == 9
    assert (local(after[6]).date() - local(after[5]).date()).days >= 2


def test_week_without_room_is_not_planned_again(store):
    sunday_night = ts(2026, 12, 20, 20, 0)
    ensure_slots(store, sunday_night, TZ)
    before = store.open_slots()
    assert len(before) == 3 and before[0] >= ts(2026, 12, 21, 0, 0)
    ensure_slots(store, sunday_night + 60, TZ)
    assert store.open_slots() == before


def test_changing_settings_keeps_the_next_day_and_repicks_the_rest(store):
    for seed in range(30):
        store = Store(f"{store.path}-{seed}")
        rng = np.random.default_rng(seed)
        ensure_slots(store, ts(2026, 12, 21, 0, 0), TZ, rng)
        now = store.open_slots()[0] - 3600
        near = [at for at in store.open_slots() if at <= now + DAY]
        change_settings(store, Settings(5, 16, 22), now, TZ, rng)
        assert load_settings(store) == Settings(5, 16, 22)
        slots = store.open_slots()
        assert [at for at in slots if at <= now + DAY] == near
        assert all(16 <= local(at).hour < 22 for at in slots if at not in near)
        days = [local(at).date() for at in slots]
        assert len(set(days)) == len(days)
        weeks = [monday_of(d) for d in days]
        assert weeks.count(date(2026, 12, 28)) == 5
        assert weeks.count(date(2026, 12, 21)) <= 5
        ensure_slots(store, now + 60, TZ, rng)
        assert store.open_slots() == slots


@pytest.mark.parametrize("bad", [(0, 6, 14), (8, 6, 14), (3, 14, 6), (3, 7, 14)])
def test_bad_settings_are_refused(bad):
    with pytest.raises(ValueError):
        Settings(*bad)


def test_database_from_before_reasons_still_works(tmp_path):
    path = str(tmp_path / "queue.db")
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE slots (at INTEGER PRIMARY KEY, week TEXT, state TEXT)")
    old.execute("INSERT INTO slots VALUES (?, '2026-12-28', 'open')", (2 * 10**9,))
    old.commit()
    old.close()
    store = Store(path)
    assert store.planned_through() == "2026-12-28"
    ensure_slots(store, ts(2026, 12, 21, 0, 0), TZ)
    assert store.slots() == [
        {"at": 2 * 10**9, "week": "2026-12-28", "state": "open", "reason": None}
    ]


def test_view_matches_posts_to_slots(store):
    now = ts(2026, 12, 21, 0, 0)
    store.add_week(
        "2026-12-21",
        [(ts(2026, 12, 21, 8, 5), "Why"), (ts(2026, 12, 23, 13, 40), None)],
    )
    store.add_post("a.jpg", "a")
    view = queue_view(store, now, TZ)
    assert [(p["when"], p["reason"]) for p in view["queued"]] == [
        ("Mon 21 Dec, 8:05", "Why")
    ]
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
