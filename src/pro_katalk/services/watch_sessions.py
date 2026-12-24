"""The running and waiting watches: one small file per watch, ids and times only, never message text."""

import json
import os
import secrets
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.services.screen_lock import lock_without_waiting

ENDED_TIME_UP = "time_up"
ENDED_STOPPED = "stopped"
WATCH_ID_BYTES = 4
# An ended watch is remembered this long, so continuing it still answers how it ended
ENDED_RECORD_SECONDS = 24 * 60 * 60
# A status check holds a watch's lock for an instant: a starting run tries again before giving up
LOCK_ATTEMPTS = 5
LOCK_RETRY_SECONDS = 0.1


@dataclass(frozen=True)
class WatchSession:
    watch_id: str
    started_at: int  # epoch seconds
    ends_at: int  # never moves once set
    chat_ids: tuple[int, ...] = ()  # empty means every room
    is_reply_wait: bool = False
    should_include_own: bool = False
    should_include_muted_and_channels: bool = False
    ended_reason: str | None = None  # set once: time_up or stopped

    def is_over(self, now: float) -> bool:
        return self.ended_reason is not None or now >= self.ends_at

    def has_same_target(self, other: "WatchSession") -> bool:
        return self._target() == other._target()

    def _target(self) -> tuple:
        return (
            sorted(self.chat_ids), self.is_reply_wait, self.should_include_own, self.should_include_muted_and_channels
        )


def _folder() -> Path:
    return resolve_work_folder("watch") / "sessions"


def _path(watch_id: str) -> Path:
    return _folder() / f"{watch_id}.json"


def new_watch_id() -> str:
    return secrets.token_hex(WATCH_ID_BYTES)


def save_session(session: WatchSession) -> None:
    _folder().mkdir(parents=True, exist_ok=True)
    temporary_path = _folder() / f"{session.watch_id}.{os.getpid()}.new"
    temporary_path.write_text(json.dumps(asdict(session)), encoding="utf-8")
    os.replace(temporary_path, _path(session.watch_id))


def load_session(watch_id: str) -> WatchSession | None:
    # The id comes from the command line and names a file
    if not watch_id.isalnum():
        return None
    try:
        saved = json.loads(_path(watch_id).read_text(encoding="utf-8"))
        return WatchSession(**{**saved, "chat_ids": tuple(saved["chat_ids"])})
    except (OSError, ValueError, KeyError, TypeError):
        return None


def require_session(watch_id: str) -> WatchSession:
    session = load_session(watch_id)
    if session is None:
        raise ProKaTalkError("watch_not_found", "No watch has this id", ["pro-katalk watch --status"])
    return session


def delete_session(watch_id: str) -> None:
    _path(watch_id).unlink(missing_ok=True)
    _path(watch_id).with_suffix(".lock").unlink(missing_ok=True)


def list_sessions(now: float) -> list[WatchSession]:
    """Watches that have not reached their end, oldest first; long ended records are removed on the way"""
    sessions = []
    for path in _folder().glob("*.json"):
        session = load_session(path.stem)
        if session is None:
            continue
        if now - session.ends_at > ENDED_RECORD_SECONDS:
            delete_session(session.watch_id)
        elif not session.is_over(now):
            sessions.append(session)
    return sorted(sessions, key=lambda session: session.started_at)


def end_session(watch_id: str, reason: str) -> None:
    """The first reason stays: a watch stopped by another session is not reported as time up"""
    session = load_session(watch_id)
    if session is not None and session.ended_reason is None:
        save_session(WatchSession(**{**asdict(session), "ended_reason": reason}))


@contextmanager
def _try_lock(watch_id: str):
    """True while this process holds the watch; the system drops it when a process dies"""
    _folder().mkdir(parents=True, exist_ok=True)
    with open(_path(watch_id).with_suffix(".lock"), "ab") as handle:
        try:
            lock_without_waiting(handle)
        except OSError:
            yield False
            return
        yield True


def is_session_running(watch_id: str) -> bool:
    """A killed run must not look alive, so the lock is asked, not a saved process number"""
    with _try_lock(watch_id) as is_free:
        return not is_free


@contextmanager
def hold_session(watch_id: str):
    for _ in range(LOCK_ATTEMPTS):
        with _try_lock(watch_id) as is_held:
            if is_held:
                yield
                return
        time.sleep(LOCK_RETRY_SECONDS)
    raise ProKaTalkError(
        "watch_already_running", "This watch is already being waited on", ["pro-katalk watch --status"]
    )
