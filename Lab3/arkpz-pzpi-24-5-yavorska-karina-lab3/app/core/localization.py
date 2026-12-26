"""Local time and date format per language; locale aware sorting of names."""

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DATE_TIME_FORMATS = {"uk": "%d.%m.%Y %H:%M", "en": "%m/%d/%Y %I:%M %p"}

# MongoDB collation: sorting follows the alphabet of the language
# (Ukrainian «є», «і», «ї», «ґ» take their places instead of code point order).
COLLATIONS = {"uk": {"locale": "uk"}, "en": {"locale": "en"}}


def to_local(moment: datetime, timezone: str) -> datetime:
    try:
        return moment.astimezone(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        return moment


def format_local(moment: datetime | None, timezone: str, locale: str) -> str | None:
    """Date and time in the zone time zone, formatted for the language."""
    if moment is None:
        return None
    local = to_local(moment, timezone)
    return f"{local.strftime(DATE_TIME_FORMATS.get(locale, DATE_TIME_FORMATS['uk']))} {local:%Z}"
