"""What the assistant did, on this computer only: ids, times and results, never a word of a message."""

import json
import time

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.services.assistant_grants import FEATURE_FOLDER

LOG_FILE_NAME = "log.jsonl"

EVENT_ON = "on"
EVENT_OFF = "off"
EVENT_REACTION = "reaction"
EVENT_ANSWER = "answer"
EVENT_WORKING_NOTE = "working_note"
# Results after which something is, or may be, in the chat
RESULTS_THAT_LEFT = ("sent", "quote_not_confirmed", "send_not_confirmed")


def _path():
    return resolve_work_folder(FEATURE_FOLDER) / LOG_FILE_NAME


def write_log(event: str, chat_id: int, result: str, **details) -> None:
    """details: ids, counts and flags only"""
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=OWNER_ONLY_FILE_MODE)
    entry = {"at": int(time.time()), "event": event, "chat_id": chat_id, "result": result, **details}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_log() -> list[dict]:
    """Oldest first; a broken line is left out"""
    try:
        lines = _path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    entries = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def find_answers(chat_id: int, since: float = 0, event: str = EVENT_ANSWER) -> list[dict]:
    """Answers that left the tool: what the limits count, so off and on again does not reset them"""
    return [
        entry for entry in read_log()
        if entry.get("event") == event and entry.get("chat_id") == chat_id
        and entry.get("result") in RESULTS_THAT_LEFT and entry.get("at", 0) >= since
    ]
