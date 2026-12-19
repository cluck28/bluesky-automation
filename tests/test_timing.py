from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np

from scheduler.timing import TimingModel

TZ = ZoneInfo("America/Toronto")
DAY = 86400
NOW = int(datetime(2026, 12, 21, tzinfo=TZ).timestamp())


def history(rng, effect=lambda local: 0, growth=0.0, posts=208, noise=0.4):
    """A post every other day or so, between 6:00 and 14:00."""
    rows = []
    for i in range(posts):
        day = datetime.fromtimestamp(NOW - (posts - i) * 2.5 * DAY - 8 * DAY, TZ)
        local = day.replace(hour=int(rng.integers(6, 14)), minute=0)
        level = 4 + growth * i / posts + effect(local) + rng.normal(0, noise)
        rows.append(
            {
                "posted_at": int(local.timestamp()),
                "video": 0,
                "likes": int(np.exp(level)),
            }
        )
    return rows


def share_of_wins(rows, block, rng, draws=300):
    model = TimingModel(rows, NOW, TZ)
    blocks = range(3, 7)
    wins = [
        max(blocks, key=lambda b: e[7 + b])
        for e in (model.draw(rng) for _ in range(draws))
    ]
    return wins.count(block) / draws


def test_real_effect_is_favoured_and_noise_is_not():
    rng = np.random.default_rng(0)
    strong = [
        share_of_wins(history(rng, lambda t: 0.35 * (t.hour >= 12)), 6, rng)
        for _ in range(20)
    ]
    noise = [share_of_wins(history(rng), 6, rng) for _ in range(20)]
    assert np.mean(strong) > 0.8
    assert 0.1 < np.mean(noise) < 0.4


def test_follower_growth_is_not_mistaken_for_timing():
    # Likes grow e-fold, and the account moved from mornings to middays meanwhile.
    rng = np.random.default_rng(1)
    shares = []
    for _ in range(20):
        rows = history(rng, growth=1.0)
        for i, row in enumerate(rows):
            local = datetime.fromtimestamp(row["posted_at"], TZ)
            midday = rng.random() < i / len(rows)
            local = local.replace(hour=12 if midday else 6)
            row["posted_at"] = int(local.timestamp())
        shares.append(share_of_wins(rows, 6, rng))
    assert np.mean(shares) < 0.5


def test_recent_posts_are_ignored():
    rows = [{"posted_at": NOW - 6 * DAY, "video": 0, "likes": 5}]
    assert TimingModel(rows, NOW, TZ).block_counts.sum() == 0


def test_hours_are_local():
    noon = int(datetime(2026, 7, 1, 12, 30, tzinfo=TZ).timestamp())
    model = TimingModel([{"posted_at": noon, "video": 0, "likes": 5}], NOW, TZ)
    assert model.block_counts[6] == 1


def test_reasons_claim_no_more_than_the_evidence():
    rng = np.random.default_rng(2)
    allowed = [3, 4, 5, 6]
    monday = date(2026, 12, 21)
    strong = TimingModel(history(rng, lambda t: 0.5 * (t.hour >= 12)), NOW, TZ)
    assert strong.reason(monday, 6, allowed) == "Has done well: Mondays, 12:00-14:00"
    assert "Has done well" not in strong.reason(monday, 3, allowed)
    assert "Testing" in TimingModel([], NOW, TZ).reason(monday, 3, allowed)
