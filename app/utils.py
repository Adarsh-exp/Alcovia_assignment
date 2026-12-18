"""Small helpers for dates and times. Everything is kept in IST (+05:30)."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def parse_datetime(text):
    """Turn '2026-12-28T17:30:00+05:30' (or '...Z') into a datetime with timezone.
    A time with no timezone is treated as IST. Raises ValueError if it is not a full date+time."""
    if not isinstance(text, str):
        raise ValueError("not a string")
    text = text.strip()
    if "T" not in text and " " not in text:
        raise ValueError("date without a time")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=IST)
    return moment


def format_datetime(moment):
    """Always print in IST, e.g. 2026-12-22T18:00:00+05:30."""
    return moment.astimezone(IST).isoformat()


def parse_date(text):
    """Strict 'YYYY-MM-DD' only. Raises ValueError otherwise."""
    return datetime.strptime(text.strip(), "%Y-%m-%d").date()


def parse_messy_date(text):
    """Used for the progress logs: accepts 2026-12-17 and also 17/12/2026 (day first)."""
    text = text.strip()
    if "/" in text:
        return datetime.strptime(text, "%d/%m/%Y").date()
    return parse_date(text)
