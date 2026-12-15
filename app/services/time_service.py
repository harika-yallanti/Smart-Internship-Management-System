from datetime import datetime, timezone
from zoneinfo import ZoneInfo

INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")


def get_utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def format_india_time(value, format_string="%I:%M %p"):
    if value is None:
        return "--"

    return value.replace(
        tzinfo=timezone.utc
    ).astimezone(INDIA_TIMEZONE).strftime(format_string)
