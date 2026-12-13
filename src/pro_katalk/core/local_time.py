"""A time typed by the user, as local time."""

from datetime import datetime

from pro_katalk.core.errors import ProKaTalkError


def parse_local_time(text: str) -> datetime:
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise ProKaTalkError(
            "invalid_time", f"Cannot read time: {text}", ["Use ISO form, e.g. 2026-12-01 or 2026-12-01T09:30"]
        ) from error
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment
