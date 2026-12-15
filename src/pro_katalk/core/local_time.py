"""A time typed by the user, as local time."""

import re
from datetime import datetime

from pro_katalk.core.errors import ProKaTalkError

ISO_LOCAL_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?$")


def parse_local_time(text: str) -> datetime:
    if not ISO_LOCAL_TIME.fullmatch(text):
        raise ProKaTalkError(
            "invalid_time", f"Cannot read time: {text}", ["Use ISO form, e.g. 2026-12-01 or 2026-12-01T09:30"]
        )
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise ProKaTalkError(
            "invalid_time", f"Cannot read time: {text}", ["Use ISO form, e.g. 2026-12-01 or 2026-12-01T09:30"]
        ) from error
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment


def parse_time_range(since: str | None, until: str | None) -> tuple[datetime | None, datetime | None]:
    since_time = parse_local_time(since) if since is not None else None
    until_time = parse_local_time(until) if until is not None else None
    if since_time is not None and until_time is not None and since_time > until_time:
        raise ProKaTalkError(
            "invalid_time",
            f"--since ({since}) must not be later than --until ({until})",
            ["Use ISO form, e.g. 2026-12-01 or 2026-12-01T09:30"],
        )
    return since_time, until_time
