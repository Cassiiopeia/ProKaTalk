"""Which items the last contact sheet numbered, so a later save picks the same ones."""

import hashlib
import json
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.history_export_parsing import ExportedMessage


def _record_path(folder: Path, title: str, since: str, until: str | None) -> Path:
    key = hashlib.sha256(json.dumps([title, since, until]).encode()).hexdigest()[:16]
    return folder / f"media-listing-{key}.json"


def _item_keys(wanted: list[ExportedMessage]) -> list[list[str]]:
    return [[message.date, message.time, message.sender] for message in wanted]


def remember_listing(folder: Path, title: str, since: str, until: str | None, wanted: list[ExportedMessage]) -> None:
    _record_path(folder, title, since, until).write_text(json.dumps(_item_keys(wanted)), encoding="utf-8")


def shift_to_current_numbers(
    folder: Path, title: str, since: str, until: str | None, numbers: list[int], wanted: list[ExportedMessage]
) -> list[int]:
    """Newer arrivals go to the front of a newest-first list, so the listed numbers move by that many."""
    try:
        listed = json.loads(_record_path(folder, title, since, until).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return numbers
    current = _item_keys(wanted)
    added_count = len(current) - len(listed)
    if added_count < 0 or current[added_count:] != listed or not all(1 <= number <= len(listed) for number in numbers):
        raise ProKaTalkError(
            "media_list_changed",
            "The items of that time differ from the sheet, or a number is not on it; nothing was downloaded",
            ["Run media with the same --date again and pick from the new sheet"],
        )
    return [number + added_count for number in numbers]
