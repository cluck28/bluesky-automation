"""Picks posting slots and matches queued posts to them."""

import math
import random
from datetime import date, datetime, timedelta
from itertools import combinations
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from scheduler.store import Store

POSTS_PER_WEEK = 3
FIRST_HOUR, LAST_HOUR = 6, 14
BLOCK_HOURS = 2


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def min_day_gap(per_week: int) -> int:
    return max(1, math.ceil(7 / per_week) - 1)


def _spread_days(
    days: List[date], last: Optional[date], per_week: int
) -> List[Tuple[date, ...]]:
    """Every way to pick the most days that fit, up to per_week, keeping the gap."""
    gap = timedelta(days=min_day_gap(per_week))
    if last:
        days = [d for d in days if d - last >= gap]
    for count in range(min(per_week, len(days)), 0, -1):
        fits = [
            picked
            for picked in combinations(days, count)
            if all(b - a >= gap for a, b in zip(picked, picked[1:]))
        ]
        if fits:
            return fits
    return []


def plan_week(
    monday: date,
    last: Optional[date],
    now: datetime,
    per_week: int = POSTS_PER_WEEK,
    rng: random.Random = random,
) -> List[int]:
    """Slot times for one week, all after now. `last` is the day of the previous slot."""
    blocks = {}
    for offset in range(7):
        day = monday + timedelta(days=offset)
        starts = [
            datetime(day.year, day.month, day.day, hour, tzinfo=now.tzinfo)
            for hour in range(FIRST_HOUR, LAST_HOUR, BLOCK_HOURS)
        ]
        starts = [s for s in starts if s.timestamp() > now.timestamp()]
        if starts:
            blocks[day] = starts
    choices = _spread_days(list(blocks), last, per_week)
    if not choices:
        return []
    times = []
    for day in rng.choice(choices):
        minute = rng.randrange(BLOCK_HOURS * 60)
        times.append(int(rng.choice(blocks[day]).timestamp()) + minute * 60)
    return times


def ensure_slots(
    store: Store, now: int, tz: ZoneInfo, rng: random.Random = random
) -> None:
    """Pick slots for this week and next. Slots already picked are never moved."""
    local_now = datetime.fromtimestamp(now, tz)
    this_monday = monday_of(local_now.date())
    for monday in (this_monday, this_monday + timedelta(days=7)):
        slots = store.slots()
        week = monday.isoformat()
        if any(slot["week"] == week for slot in slots):
            continue
        earlier = [s["at"] for s in slots if s["week"] < week]
        last = datetime.fromtimestamp(max(earlier), tz).date() if earlier else None
        store.add_slots(week, plan_week(monday, last, local_now, rng=rng))


def queue_view(store: Store, now: int, tz: ZoneInfo) -> Dict:
    """Everything the Schedule and Gallery pages show."""
    queued = store.posts("queued")
    slots = store.open_slots()
    for post, at in zip(queued, slots):
        post["when"] = slot_time(at, tz)
        post["day"] = datetime.fromtimestamp(at, tz).strftime("%a")
    # Beyond the picked slots, only the week is known.
    this_monday = monday_of(datetime.fromtimestamp(now, tz).date())
    weeks = [date.fromisoformat(slot["week"]) for slot in store.slots()]
    next_unplanned = max(
        [this_monday] + [monday + timedelta(days=7) for monday in weeks]
    )
    for i, post in enumerate(queued[len(slots) :]):
        monday = next_unplanned + timedelta(days=7 * (i // POSTS_PER_WEEK))
        post["when"] = post["day"] = f"Week of {monday.day} {monday:%b}"
    return {
        "queued": queued,
        "empty_slots": [slot_time(at, tz) for at in slots[len(queued) :]],
        "drafts": store.posts("draft"),
        "publishing": store.posts("publishing"),
        "failed": store.posts("failed"),
        "problem": store.status("problem"),
    }


def slot_time(at: int, tz: ZoneInfo) -> str:
    local = datetime.fromtimestamp(at, tz)
    return f"{local:%a} {local.day} {local:%b}, {local.hour}:{local:%M}"
