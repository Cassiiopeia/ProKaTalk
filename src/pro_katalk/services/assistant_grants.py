"""The rooms the user let the assistant answer, each until a time. Kept apart from config: it ends by itself."""

import json
import os
import time
from dataclasses import asdict, dataclass, field

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

FEATURE_FOLDER = "assistant"
GRANTS_FILE_NAME = "rooms.json"
TITLES_FILE_NAME = "screen_titles.json"

CALLERS_ME = "me"
CALLERS_PEOPLE = "people"  # the user and the people listed in caller_ids
CALLERS_ANYONE = "anyone"
# called: only a call wakes the agent. all: what others write does too, and the agent decides whether to answer
MODE_CALLED = "called"
MODE_ALL = "all"
MODES = (MODE_CALLED, MODE_ALL)
# Whose messages get a reaction unasked: the user's calls, other people's, or both
REACT_MINE = "mine"
REACT_OTHERS = "others"
REACT_BOTH = "both"
REACT_TARGETS = (REACT_MINE, REACT_OTHERS, REACT_BOTH)


@dataclass
class Grant:
    chat_id: int
    started_at: int  # epoch seconds
    until: int
    callers: str = CALLERS_ME
    react_to: str = REACT_MINE
    caller_ids: list[int] = field(default_factory=list)
    mode: str = MODE_CALLED
    call_times_by_sender: dict[str, list[int]] = field(default_factory=dict)  # other people's, for the limit
    seen_log_id: int = 0  # the newest message wait has looked at
    last_answer_at: int = 0  # a follow-up is heard for a while after this
    answer_count_by_log_id: dict[str, int] = field(default_factory=dict)
    sent_log_ids: list[int] = field(default_factory=list)  # the assistant's own messages: never a call
    follow_up_log_ids: list[int] = field(default_factory=list)  # handed out by wait as follow-ups

    def is_active(self, now: float) -> bool:
        return now < self.until


def _path(name: str):
    return resolve_work_folder(FEATURE_FOLDER) / name


def _read(name: str) -> dict:
    try:
        saved = json.loads(_path(name).read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, content: dict) -> None:
    path = _path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f"{path.name}.{os.getpid()}.new")
    temporary_path.touch(mode=OWNER_ONLY_FILE_MODE)
    temporary_path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary_path, path)


def load_grants(now: float | None = None) -> dict[int, Grant]:
    """Only grants still running: an ended one is as if it never was"""
    moment = time.time() if now is None else now
    grants = {}
    for entry in _read(GRANTS_FILE_NAME).values():
        try:
            grant = Grant(**entry)
        except TypeError:
            continue  # a broken entry gives no permission
        if grant.is_active(moment):
            grants[grant.chat_id] = grant
    return grants


def find_grant(chat_id: int) -> Grant | None:
    return load_grants().get(chat_id)


def save_grant(grant: Grant) -> None:
    grants = load_grants()
    grants[grant.chat_id] = grant
    _write(GRANTS_FILE_NAME, {str(chat_id): asdict(item) for chat_id, item in grants.items()})


def update_grant(chat_id: int, change) -> None:
    """Read again before writing: wait and answer run side by side, and an off must stay off"""
    grant = find_grant(chat_id)
    if grant is not None:
        change(grant)
        save_grant(grant)


def delete_grants(chat_ids: list[int] | None) -> list[int]:
    """None means every room; the ids that were on"""
    grants = load_grants()
    removed = [chat_id for chat_id in grants if chat_ids is None or chat_id in chat_ids]
    _write(GRANTS_FILE_NAME, {str(key): asdict(item) for key, item in grants.items() if key not in removed})
    return removed


def remember_screen_title(chat_id: int, title: str) -> None:
    """A title the message rows have proven once; every later use is proven by the rows again"""
    titles = _read(TITLES_FILE_NAME)
    if titles.get(str(chat_id)) != title:
        _write(TITLES_FILE_NAME, {**titles, str(chat_id): title})


def recall_screen_title(chat_id: int) -> str | None:
    title = _read(TITLES_FILE_NAME).get(str(chat_id))
    return title if isinstance(title, str) and title else None
