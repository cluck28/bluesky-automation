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
