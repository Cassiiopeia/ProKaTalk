"""Which quiet spell each wait has already been told about, so one spell is said once."""

import json

from pro_katalk.core.pro_katalk_paths import resolve_work_folder

FEATURE_FOLDER = "receiving"
FILE_NAME = "quiet_told.json"
# Old watches leave entries behind; only the latest few are kept
KEPT_ENTRIES = 20


def take_news_of(waiter: str, newest_message_at: str) -> bool:
    """True the first time this waiter hears of the spell that began after that message"""
    path = resolve_work_folder(FEATURE_FOLDER) / FILE_NAME
    try:
        told = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        told = {}
    if not isinstance(told, dict):
        told = {}
    if told.get(waiter) == newest_message_at:
        return False
    told.pop(waiter, None)
    told[waiter] = newest_message_at
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(list(told.items())[-KEPT_ENTRIES:])), encoding="utf-8")
    return True
