from datetime import datetime

from flask import Flask


def short_date(value: object, with_time: bool = True) -> str:
    """Format a schedule date as 'Mon 10:00' (or 'Mon'); 'TBD' when missing."""
    if not isinstance(value, str):
        return "TBD"
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return "TBD"
    return parsed.strftime("%a %H:%M" if with_time else "%a")


def caption_text(value: object) -> str:
    """Caption as display text; '' for missing values (pandas reads blanks as NaN)."""
    if not isinstance(value, str):
        return ""
    return value.strip()


def register(app: Flask) -> None:
    app.jinja_env.filters["short_date"] = short_date
    app.jinja_env.filters["caption_text"] = caption_text
