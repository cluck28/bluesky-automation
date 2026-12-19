import pandas as pd

from analytics.aggregations import (
    agg_engagement_by_hour,
    agg_post_engagement_by_post_day,
    agg_post_engagement_by_post_hour,
)

_SERIES = {"labels": [], "values": []}
_STACKED = {"labels": [], "datasets": []}

CTX = dict(
    handle="me.bsky.social",
    followers=10,
    following=5,
    posts=3,
    engagement_rate=1.5,
    average_likes=4,
    top_liked_post_img="https://e/1.jpg",
    top_likes_count=9,
    top_bookmarked_post_img="https://e/2.jpg",
    top_bookmarked_count=2,
    top_reposted_post_img="https://e/3.jpg",
    top_reposted_count=1,
    total_likes=_SERIES,
    avg_likes=_SERIES,
    total_posts=_SERIES,
    stacked_totals=_STACKED,
    stacked_averages=_STACKED,
    average_likes_by_type=_STACKED,
    post_engagement_by_post_day=_SERIES,
    post_engagement_by_post_hour=_SERIES,
)


def test_pills_default_month(render):
    html = render("analytics.html", path="/analytics", **CTX)
    assert (
        '<a class="m-pill active" href="/analytics?period=month" '
        'aria-current="true">Monthly</a>'
    ) in html
    assert "periodSelect" not in html


def test_pills_follow_query(render):
    html = render("analytics.html", path="/analytics?period=week", **CTX)
    assert 'class="m-pill active" href="/analytics?period=week"' in html
    assert html.count("m-pill active") == 1


def test_pills_unknown_period_falls_back(render):
    html = render("analytics.html", path="/analytics?period=bogus", **CTX)
    assert 'class="m-pill active" href="/analytics?period=month"' in html


def test_charts_have_help_and_fixed_height(render):
    html = render("analytics.html", path="/analytics", **CTX)
    assert html.count('<details class="m-help">') == 8
    assert "maintainAspectRatio: false" in html


def test_day_and_hour_charts_use_local_time():
    # 02:30 on Tuesday in UTC is 21:30 on Monday in Toronto.
    when = pd.Timestamp("2026-12-15T02:30:00Z")
    feed = pd.DataFrame({"indexed_at": [when], "like_count": [5]})
    assert agg_post_engagement_by_post_day(feed)["labels"] == [0]
    assert agg_post_engagement_by_post_hour(feed)["labels"] == [21]
    events = pd.DataFrame({"indexed_at": [when], "type": ["post"]})
    assert agg_engagement_by_hour(events)["labels"] == [21]
