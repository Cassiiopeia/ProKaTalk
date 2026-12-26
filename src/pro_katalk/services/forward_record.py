"""What was already shared where: log id, target chat id and time only, so nothing goes to a room twice by mistake."""

import json
import os
import time
from pathlib import Path

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

RECORD_KEEP_SECONDS = 7 * 24 * 60 * 60


def _record_path() -> Path:
    return resolve_work_folder("forward") / "shared.json"


def _read_entries() -> list[dict]:
    try:
        entries = json.loads(_record_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [entry for entry in entries if entry["at"] > time.time() - RECORD_KEEP_SECONDS]


def find_already_shared(log_ids: list[int], target_chat_id: int) -> list[int]:
    shared = {entry["log_id"] for entry in _read_entries() if entry["chat_id"] == target_chat_id}
    return [log_id for log_id in log_ids if log_id in shared]


def record_shared(log_id: int, target_chat_id: int) -> dict:
    """Returns the entry it added"""
    entry = {"log_id": log_id, "chat_id": target_chat_id, "at": int(time.time())}
    _write_entries([*_read_entries(), entry])
    return entry


def forget_shared(entry: dict) -> None:
    """Takes back one entry of a share that stopped before confirm; an earlier share of the same stays"""
    entries = _read_entries()
    if entry in entries:
        del entries[len(entries) - 1 - entries[::-1].index(entry)]
        _write_entries(entries)


def _write_entries(entries: list[dict]) -> None:
    path = _record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replaced in one step: a half written record would forget what was shared
    part_path = path.with_suffix(".part")
    part_path.write_text(json.dumps(entries), encoding="utf-8")
    os.chmod(part_path, OWNER_ONLY_FILE_MODE)
    os.replace(part_path, path)
