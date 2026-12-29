"""The rooms the user let the assistant answer, each until a time. Kept apart from config: it ends by itself."""

import hashlib
import json
import os
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.services.assistant_limits import LONGEST_GRANT_SECONDS, LONGEST_WIDENED_GRANT_SECONDS
from pro_katalk.services.screen_lock import lock_without_waiting

FEATURE_FOLDER = "assistant"
GRANTS_FILE_NAME = "rooms.json"
TITLES_FILE_NAME = "screen_titles.json"
# What the user said yes to, one fingerprint per room, and the latest clock reading seen
APPROVALS_FILE_NAME = "approvals.json"
# A clock set back further than this ends every grant; written again only when it moved this far
CLOCK_SLACK_SECONDS = 60
CLOCK_WRITE_SECONDS = 30
# Held around every read-change-write of the grants, so an off is never written over
STATE_LOCK_NAME = "state.lock"
# Held while one answer goes out and while a wait claims a call: the sent message is recorded before it is read
ANSWER_LOCK_NAME = "answer.lock"
LOCK_WAIT_SECONDS = 10.0
LOCK_POLL_SECONDS = 0.1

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
    is_name_collision_told: bool = False  # the agent was told once that a member now has a calling word
    heard_since: int = 0  # turned on again while running: what was not handed over yet is still heard
    others_heard_since: int = 0  # the same for other people: not carried past a widening
    call_times_by_sender: dict[str, list[int]] = field(default_factory=dict)  # other people's, for the limit
    seen_log_id: int = 0  # the newest message wait has looked at
    last_answer_at: int = 0  # a follow-up is heard for a while after this
    sent_log_ids: list[int] = field(default_factory=list)  # the assistant's own messages: never a call
    follow_up_log_ids: list[int] = field(default_factory=list)  # handed out by wait as follow-ups
    limit_told_ids: list[int] = field(default_factory=list)  # people whose limit the agent was told of once
    keep_window: bool = False  # the room's window stays open for a quicker reaction: new messages show as read

    def listens_from(self, is_own: bool) -> int:
        """Messages from this moment count. Never further back than a grant may last"""
        since = self.heard_since if is_own else self.others_heard_since
        is_carried_over = since and 0 < self.started_at - since <= LONGEST_GRANT_SECONDS
        return since if is_carried_over else self.started_at

    def is_wider_than(self, before: "Grant") -> bool:
        """Does it let other people do more than the grant it replaces"""
        ranks = (CALLERS_ME, CALLERS_PEOPLE, CALLERS_ANYONE)
        return (
            ranks.index(self.callers) > ranks.index(before.callers)
            or not set(self.caller_ids) <= set(before.caller_ids)
            or (self.mode == MODE_ALL and before.mode != MODE_ALL)
            or (self.react_to != REACT_MINE and before.react_to == REACT_MINE)
        )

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


@contextmanager
def hold_lock(name: str, wait_seconds: float = LOCK_WAIT_SECONDS):
    folder = resolve_work_folder(FEATURE_FOLDER)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "ab") as handle:
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                lock_without_waiting(handle)
                break
            except OSError as error:
                if time.monotonic() >= deadline:
                    raise ProKaTalkError(
                        "another_command_running", "The assistant is busy with another command; nothing was done",
                        ["Wait for it to finish, then run again"],
                    ) from error
                time.sleep(LOCK_POLL_SECONDS)
        yield


def _is_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_grant(entry) -> Grant | None:
    """A broken entry gives no permission"""
    try:
        grant = Grant(**entry)
    except TypeError:
        return None
    numbers = (grant.chat_id, grant.started_at, grant.until, grant.seen_log_id, grant.last_answer_at, grant.heard_since,
               grant.others_heard_since)
    lists = (grant.caller_ids, grant.sent_log_ids, grant.follow_up_log_ids, grant.limit_told_ids)
    is_valid = (
        all(_is_number(number) for number in numbers)
        and all(isinstance(items, list) and all(_is_number(item) for item in items) for items in lists)
        and grant.callers in (CALLERS_ME, CALLERS_PEOPLE, CALLERS_ANYONE)
        and grant.react_to in REACT_TARGETS
        and grant.mode in MODES
        and isinstance(grant.keep_window, bool)
        and isinstance(grant.call_times_by_sender, dict)
        and all(isinstance(times, list) and all(_is_number(at) for at in times)
                for times in grant.call_times_by_sender.values())
    )
    return grant if is_valid else None


def fingerprint(grant: Grant) -> str:
    """The parts the user approved; wait and answer change the others"""
    approved = [grant.chat_id, grant.started_at, grant.until, grant.callers, sorted(grant.caller_ids), grant.react_to,
                grant.mode, *([True] if grant.keep_window else [])]
    return hashlib.sha256(json.dumps(approved).encode("utf-8")).hexdigest()


def _is_within_caps(grant: Grant, now: float) -> bool:
    """Cut to the limits in code whatever the file says"""
    is_widened = grant.callers != CALLERS_ME or grant.mode == MODE_ALL
    longest = LONGEST_WIDENED_GRANT_SECONDS if is_widened else LONGEST_GRANT_SECONDS
    return 0 < grant.started_at <= now + CLOCK_SLACK_SECONDS and grant.until - grant.started_at <= longest


def load_grants(now: float | None = None) -> dict[int, Grant]:
    """Only grants still running and approved. An ended one loses its approval, so no clock brings it back"""
    moment = time.time() if now is None else now
    approvals = _read(APPROVALS_FILE_NAME)
    seen_at, by_chat_id = approvals.get("seen_at"), approvals.get("by_chat_id")
    seen_at = seen_at if _is_number(seen_at) else 0
    by_chat_id = dict(by_chat_id) if isinstance(by_chat_id, dict) else {}
    is_changed = False
    if moment < seen_at - CLOCK_SLACK_SECONDS:
        by_chat_id, seen_at, is_changed = {}, int(moment), True
    grants = {}
    for entry in _read(GRANTS_FILE_NAME).values():
        grant = _parse_grant(entry)
        if grant is None or by_chat_id.get(str(grant.chat_id)) != fingerprint(grant):
            continue
        if grant.is_active(moment) and _is_within_caps(grant, moment):
            grants[grant.chat_id] = grant
        else:
            del by_chat_id[str(grant.chat_id)]
            is_changed = True
    if is_changed or (by_chat_id and moment - seen_at >= CLOCK_WRITE_SECONDS):
        _write(APPROVALS_FILE_NAME, {"seen_at": int(max(seen_at, moment)), "by_chat_id": by_chat_id})
    return grants


def find_grant(chat_id: int) -> Grant | None:
    return load_grants().get(chat_id)


def _write_grants(grants: dict[int, Grant]) -> None:
    _write(GRANTS_FILE_NAME, {str(chat_id): asdict(item) for chat_id, item in grants.items()})


def save_grant(grant: Grant) -> None:
    """A newly approved grant: only turning on comes here"""
    with hold_lock(STATE_LOCK_NAME):
        approvals = _read(APPROVALS_FILE_NAME).get("by_chat_id")
        approvals = approvals if isinstance(approvals, dict) else {}
        _write(APPROVALS_FILE_NAME, {
            "seen_at": int(time.time()), "by_chat_id": {**approvals, str(grant.chat_id): fingerprint(grant)},
        })
        _write_grants({**load_grants(), grant.chat_id: grant})


def update_grant(chat_id: int, change) -> None:
    """Read again under the lock: a grant turned off meanwhile stays off"""
    with hold_lock(STATE_LOCK_NAME):
        grants = load_grants()
        if chat_id in grants:
            change(grants[chat_id])
            _write_grants(grants)


def delete_grants(chat_ids: list[int] | None) -> list[int]:
    """None means every room, a broken file included; the ids that were on"""
    with hold_lock(STATE_LOCK_NAME):
        grants = load_grants()
        removed = [chat_id for chat_id in grants if chat_ids is None or chat_id in chat_ids]
        _write_grants({key: item for key, item in grants.items() if chat_ids is not None and key not in removed})
        return removed


def remember_screen_title(chat_id: int, title: str) -> None:
    """A title the message rows have proven once; every later use is proven by the rows again"""
    titles = _read(TITLES_FILE_NAME)
    if titles.get(str(chat_id)) != title:
        _write(TITLES_FILE_NAME, {**titles, str(chat_id): title})


def recall_screen_title(chat_id: int) -> str | None:
    title = _read(TITLES_FILE_NAME).get(str(chat_id))
    return title if isinstance(title, str) and title else None
