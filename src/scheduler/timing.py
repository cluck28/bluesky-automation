"""Learns which days and hours do well from past likes. No database or network access."""

from datetime import date, datetime
from typing import Dict, List
from zoneinfo import ZoneInfo

import numpy as np

BLOCK_HOURS = 2
BLOCKS = 24 // BLOCK_HOURS
SETTLE_SECONDS = 7 * 86400  # Likes on newer posts are still arriving.
NEIGHBOURS = 7  # Posts on each side that set what was normal at the time.

# How far effects are expected to stray from zero, in log-likes (0.1 is about 10%).
# Small values mean it takes real evidence, not a lucky post or two, to move one.
TIME_SPREAD = 0.1
OTHER_SPREAD = 0.5
MIN_NOISE = 0.3

_VIDEO = 7 + BLOCKS
_BASE = _VIDEO + 1


class TimingModel:
    """Bayesian linear model: likes relative to neighbours = weekday + block + video."""

    def __init__(self, history: List[Dict], now: int, tz: ZoneInfo):
        posts = sorted(
            (p for p in history if p["posted_at"] <= now - SETTLE_SECONDS),
            key=lambda p: p["posted_at"],
        )
        likes = np.log1p([p["likes"] for p in posts])
        x = np.zeros((len(posts), _BASE + 1))
        for row, post in zip(x, posts):
            local = datetime.fromtimestamp(post["posted_at"], tz)
            row[local.weekday()] = 1
            row[7 + local.hour // BLOCK_HOURS] = 1
            row[_VIDEO] = post["video"]
            row[_BASE] = 1
        # Comparing with neighbours keeps follower growth from looking like timing.
        y = np.array(
            [
                likes[i] - np.median(likes[max(0, i - NEIGHBOURS) : i + NEIGHBOURS + 1])
                for i in range(len(posts))
            ]
        )
        noise = max(MIN_NOISE, float(np.std(y))) if len(posts) >= 10 else 0.5
        spread = np.full(_BASE + 1, TIME_SPREAD)
        spread[_VIDEO:] = OTHER_SPREAD
        covariance = np.linalg.inv(np.diag(1 / spread**2) + x.T @ x / noise**2)
        mean = covariance @ (x.T @ y) / noise**2
        # Only weekdays and blocks are needed from here on.
        self.mean = mean[:_VIDEO]
        self.covariance = covariance[:_VIDEO, :_VIDEO]
        self.block_counts = x[:, 7:_VIDEO].sum(axis=0).astype(int)

    def draw(self, rng: np.random.Generator) -> np.ndarray:
        """One plausible set of effects: 7 weekdays, then the blocks of the day."""
        return rng.multivariate_normal(self.mean, self.covariance, method="cholesky")

    def reason(self, day: date, block: int, allowed_blocks: List[int]) -> str:
        """Why a slot was picked, claiming no more than the evidence supports."""
        # Compare this slot with the average slot it could have been.
        contrast = np.zeros(_VIDEO)
        contrast[:7] -= 1 / 7
        contrast[[7 + b for b in allowed_blocks]] -= 1 / len(allowed_blocks)
        contrast[day.weekday()] += 1
        contrast[7 + block] += 1
        lead = contrast @ self.mean
        if lead > np.sqrt(contrast @ self.covariance @ contrast):
            start = block * BLOCK_HOURS
            return f"Has done well: {day:%A}s, {start}:00-{start + BLOCK_HOURS}:00"
        if self.block_counts[block] < 10:
            return "Testing this time: few posts here so far"
        return "No clear best time yet, so trying a mix"
