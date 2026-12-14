def test_engagement_pills_and_period_from_url(client):
    html = client.get("/engagement?period=week").get_data(as_text=True)
    assert 'class="m-pill active" href="/engagement?period=week"' in html
    assert "periodSelect" not in html
    assert "new URLSearchParams(location.search)" in html


def test_engagement_layout_hooks(client):
    html = client.get("/engagement").get_data(as_text=True)
    assert html.count('<details class="m-help">') == 3
    assert 'class="load-btn m-btn-big"' in html
    assert "maintainAspectRatio: false" in html
    assert "m-audience-row" in html
