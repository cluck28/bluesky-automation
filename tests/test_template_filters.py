import math

from template_filters import caption_text, short_date


def test_short_date_with_time():
    assert short_date("2026-12-14 10:00:00") == "Mon 10:00"


def test_short_date_day_only():
    assert short_date("2026-12-14 10:00:00", with_time=False) == "Mon"


def test_short_date_missing_or_bad():
    for v in (None, math.nan, "", "not a date"):
        assert short_date(v) == "TBD"


def test_caption_text():
    assert caption_text("  hi  ") == "hi"
    for v in (None, math.nan, "", "   "):
        assert caption_text(v) == ""


def test_filters_registered(app):
    assert {"short_date", "caption_text"} <= set(app.jinja_env.filters)
