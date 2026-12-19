"""Picks posting slots and matches queued posts to them."""

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import combinations
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import numpy as np

from scheduler.store import Store
from scheduler.timing import BLOCK_HOURS, TimingModel

# Changing settings leaves slots this close alone.
KEEP_SECONDS = 86400
WEEK = timedelta(days=7)


@dataclass(frozen=True)
class Settings:
    per_week: int = 3
    first_hour: int = 6
    last_hour: int = 14

    def __post_init__(self):
        if not 1 <= self.per_week <= 7:
            raise ValueError("Choose between 1 and 7 posts a week.")
        if not 0 <= self.first_hour < self.last_hour <= 24:
            raise ValueError("The last hour must be after the first.")
        if self.first_hour % BLOCK_HOURS or self.last_hour % BLOCK_HOURS:
            raise ValueError("Hours must be even numbers.")

    @property
    def blocks(self) -> List[int]:
        return list(
            range(self.first_hour // BLOCK_HOURS, self.last_hour // BLOCK_HOURS)
        )


def load_settings(store: Store) -> Settings:
    saved = store.status("settings")
    return Settings(*map(int, saved.split(","))) if saved else Settings()


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def min_day_gap(per_week: int) -> int:
    return max(1, math.ceil(7 / per_week) - 1)


def _spread_days(
    days: List[date], last: Optional[date], count: int, gap: timedelta
) -> List[Tuple[date, ...]]:
    """Every way to pick the most days that fit, up to count, keeping the gap."""
    if last:
        days = [d for d in days if d - last >= gap]
    for size in range(min(count, len(days)), 0, -1):
        fits = [
            picked
            for picked in combinations(days, size)
            if all(b - a >= gap for a, b in zip(picked, picked[1:]))
        ]
        if fits:
            return fits
    return []


def plan_week(
    monday: date,
    last: Optional[date],
    after: datetime,
    count: int,
    settings: Settings,
    model: TimingModel,
    rng: np.random.Generator,
) -> List[Tuple[int, str]]:
    """Up to `count` slots (time, reason) in one week, all later than `after`.

    `last` is the day of the previous slot. Days and hours are picked by Thompson
    sampling: the best of one random draw from what the likes make plausible. Proven
    times win often, and uncertain ones still get a turn.
    """
    blocks = {}
    for offset in range(7):
        day = monday + timedelta(days=offset)
        free = [
            b
            for b in settings.blocks
            if _block_start(day, b, after.tzinfo).timestamp() > after.timestamp()
        ]
        if free:
            blocks[day] = free
    gap = timedelta(days=min_day_gap(settings.per_week))
    choices = _spread_days(list(blocks), last, count, gap)
    if not choices:
        return []
    effects = model.draw(rng)
    best = max(choices, key=lambda days: sum(effects[d.weekday()] for d in days))
    slots = []
    for day in best:
        effects = model.draw(rng)
        block = max(blocks[day], key=lambda b: effects[7 + b])
        start = _block_start(day, block, after.tzinfo)
        at = int(start.timestamp()) + 60 * int(rng.integers(BLOCK_HOURS * 60))
        slots.append((at, model.reason(day, block, settings.blocks)))
    return slots


def _block_start(day: date, block: int, tz) -> datetime:
    return datetime(day.year, day.month, day.day, block * BLOCK_HOURS, tzinfo=tz)


def ensure_slots(store: Store, now: int, tz: ZoneInfo, rng=None) -> None:
    """Pick slots for this week and next, once. Slots already picked are never moved."""
    local_now = datetime.fromtimestamp(now, tz)
    this_monday = monday_of(local_now.date())
    weeks = [
        monday
        for monday in (this_monday, this_monday + WEEK)
        if monday.isoformat() > store.planned_through()
    ]
    if not weeks:
        return
    settings = load_settings(store)
    model = TimingModel(store.history(), now, tz)
    for monday in weeks:
        last = _last_day([slot["at"] for slot in store.slots()], tz)
        slots = plan_week(
            monday,
            last,
            local_now,
            settings.per_week,
            settings,
            model,
            rng or np.random.default_rng(),
        )
        store.add_week(monday.isoformat(), slots)


def change_settings(
    store: Store, settings: Settings, now: int, tz: ZoneInfo, rng=None
) -> None:
    """Save settings and re-pick every open slot more than 24 hours away."""
    cutoff = now + KEEP_SECONDS
    model = TimingModel(store.history(), now, tz)
    kept = [slot for slot in store.slots() if slot["at"] <= cutoff]
    last = _last_day([slot["at"] for slot in kept], tz)
    this_monday = monday_of(datetime.fromtimestamp(now, tz).date())
    weeks = {}
    for monday in (this_monday, this_monday + WEEK):
        week = monday.isoformat()
        count = settings.per_week - sum(slot["week"] == week for slot in kept)
        weeks[week] = plan_week(
            monday,
            last,
            datetime.fromtimestamp(cutoff, tz),
            max(0, count),
            settings,
            model,
            rng or np.random.default_rng(),
        )
        if weeks[week]:
            last = _last_day([at for at, _ in weeks[week]], tz)
    saved = f"{settings.per_week},{settings.first_hour},{settings.last_hour}"
    store.replan(saved, cutoff, weeks)


def _last_day(times: List[int], tz: ZoneInfo) -> Optional[date]:
    return datetime.fromtimestamp(max(times), tz).date() if times else None


def queue_view(store: Store, now: int, tz: ZoneInfo) -> Dict:
    """Everything the Schedule and Gallery pages show."""
    settings = load_settings(store)
    queued = store.posts("queued")
    slots = [slot for slot in store.slots() if slot["state"] == "open"]
    for post, slot in zip(queued, slots):
        post["when"] = slot_time(slot["at"], tz)
        post["day"] = datetime.fromtimestamp(slot["at"], tz).strftime("%a")
        post["reason"] = slot["reason"]
    # Beyond the picked slots, only the week is known.
    next_unplanned = monday_of(datetime.fromtimestamp(now, tz).date())
    if store.planned_through():
        planned = date.fromisoformat(store.planned_through())
        next_unplanned = max(next_unplanned, planned + WEEK)
    for i, post in enumerate(queued[len(slots) :]):
        monday = next_unplanned + WEEK * (i // settings.per_week)
        post["when"] = post["day"] = f"Week of {monday.day} {monday:%b}"
    return {
        "queued": queued,
        "empty_slots": [slot_time(slot["at"], tz) for slot in slots[len(queued) :]],
        "drafts": store.posts("draft"),
        "publishing": store.posts("publishing"),
        "failed": store.posts("failed"),
        "problem": store.status("problem"),
        "settings": settings,
    }


def slot_time(at: int, tz: ZoneInfo) -> str:
    local = datetime.fromtimestamp(at, tz)
    return f"{local:%a} {local.day} {local:%b}, {local.hour}:{local:%M}"
