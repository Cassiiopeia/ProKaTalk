"""One run of a watch: find or create it, wait until news, its end or a stop. Also list and stop watches."""

import os
import time
from dataclasses import dataclass
from datetime import datetime

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.data_freshness import (
    PROBLEM_NOT_CONNECTED,
    PROBLEM_NOT_RESPONDING,
    describe_freshness,
    next_step_for,
)
from pro_katalk.services.message_watching import MessageWatch, WatchOutcome, WatchRequest
from pro_katalk.services.quiet_spell import find_quiet_spell
from pro_katalk.services.quiet_told import take_news_of
from pro_katalk.services.setting_values import read_setting
from pro_katalk.services.speaking_styles import load_speaking_styles
from pro_katalk.services.watch_sessions import (
    ENDED_STOPPED,
    ENDED_TIME_UP,
    WatchSession,
    delete_session,
    end_session,
    hold_session,
    is_session_running,
    list_sessions,
    load_session,
    new_watch_id,
    require_session,
    save_session,
)
from pro_katalk.services.watch_state import load_watch_state

# Without an end from the user
DEFAULT_WATCH_SECONDS = 30 * 60
FILE_CHECK_SECONDS = 1.0
# A burst is returned once: wait for this long without another message, but never past the longest wait
BURST_QUIET_SECONDS = 3.0
BURST_LONGEST_SECONDS = 6.0
# Reading the app window costs more than a file check, so the sign-in state is looked at less often
SIGN_IN_CHECK_SECONDS = 60.0
# One odd reading of the app must not end a long wait: the warning has to come back this much later
SIGN_IN_RECHECK_SECONDS = 10.0
# Problems that pass by themselves (a busy or starting app, a network change) have to last longer than that
LONGER_HOLD_SETTINGS = {
    PROBLEM_NOT_CONNECTED: "receiving.no_connection_seconds",
    PROBLEM_NOT_RESPONDING: "receiving.no_response_seconds",
}
# Looking back over the last days costs a scan of the messages
QUIET_CHECK_SECONDS = 5 * 60.0
ENDED_QUIET = "quiet_longer_than_usual"
ENDED_NEW_MESSAGES = "new_messages"


@dataclass(frozen=True)
class WatchRun:
    watch: dict  # watch_id, rooms, started_at, ends_at, ended_reason
    outcome: WatchOutcome | None  # None when the watch ended without news
    unreported_messages: int = 0  # came in but not shown when it ended
    is_reply_wait: bool = False
    quiet: dict | None = None  # said once per quiet spell; the watch goes on


def _format_moment(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds).astimezone().isoformat(timespec="seconds")


def _describe(session: WatchSession, directory: ChatDirectory | None, ended_reason: str | None) -> dict:
    rooms = "all"
    if session.chat_ids:
        rooms = [
            {"chat_id": chat_id, "chat": directory.room_name(chat_id) if directory else None} for chat_id in session.chat_ids
        ]
    return {
        "watch_id": session.watch_id,
        "rooms": rooms,
        "started_at": _format_moment(session.started_at),
        "ends_at": _format_moment(session.ends_at),
        "ended_reason": ended_reason,
    }


def _to_request(session: WatchSession) -> WatchRequest:
    selectors = tuple(str(chat_id) for chat_id in session.chat_ids)
    return WatchRequest(
        chat_selectors=() if session.is_reply_wait else selectors,
        reply_to_selector=selectors[0] if session.is_reply_wait else None,
        should_include_own=session.should_include_own,
        should_include_muted_and_channels=session.should_include_muted_and_channels,
    )


def start_watch(request: WatchRequest, ends_at: int | None) -> WatchRun:
    """A new watch. Without an end from the user, the same watch waiting between two runs keeps its own end"""
    database = open_database()
    watch = MessageWatch(request, database, load_watch_state())
    # A broken config stops here, not when the first message arrives
    load_speaking_styles()
    now = int(time.time())
    session = WatchSession(
        watch_id=new_watch_id(),
        started_at=now,
        ends_at=ends_at or now + DEFAULT_WATCH_SECONDS,
        chat_ids=tuple(sorted(watch.named_chat_ids)),
        is_reply_wait=request.reply_to_selector is not None,
        should_include_own=request.should_include_own,
        should_include_muted_and_channels=request.should_include_muted_and_channels,
    )
    for waiting in list_sessions(now):
        if waiting.has_same_target(session) and not is_session_running(waiting.watch_id):
            if ends_at is None:
                session = waiting
            else:
                delete_session(waiting.watch_id)
    return _run(watch, database, session)


def continue_watch(watch_id: str) -> WatchRun:
    session = require_session(watch_id)
    database = open_database()
    watch = MessageWatch(_to_request(session), database, load_watch_state())
    if session.is_over(time.time()):
        return _finish(watch, database, session, session.ended_reason or ENDED_TIME_UP)
    return _run(watch, database, session)


def _run(watch: MessageWatch, database: ChatDatabase, session: WatchSession) -> WatchRun:
    with hold_session(session.watch_id):
        save_session(session)
        try:
            missed = watch.start()
            outcome = missed or _wait(watch, database, session)
            if isinstance(outcome, dict):
                described = _describe(session, ChatDirectory(database), ENDED_QUIET)
                return WatchRun(described, None, is_reply_wait=session.is_reply_wait, quiet=outcome)
        except ProKaTalkError as error:
            error.data = {**(error.data or {}), "watch": _describe(session, ChatDirectory(database), None)}
            raise
        if outcome is None:
            saved = load_session(session.watch_id)
            return _finish(watch, database, session, (saved and saved.ended_reason) or ENDED_TIME_UP)
        return WatchRun(
            _describe(session, ChatDirectory(database), ENDED_NEW_MESSAGES), outcome, is_reply_wait=session.is_reply_wait
        )


def _finish(watch: MessageWatch, database: ChatDatabase, session: WatchSession, reason: str) -> WatchRun:
    end_session(session.watch_id, reason)
    unreported = sum(watch.count_unreported())
    return WatchRun(_describe(session, ChatDirectory(database), reason), None, unreported)


def list_watches() -> list[dict]:
    """What is being watched now, a watch between two runs included; names when the database can be read"""
    sessions = list_sessions(time.time())
    directory = None
    if sessions:
        try:
            directory = ChatDirectory(open_database())
        except ProKaTalkError:
            directory = None
    watches = []
    for session in sessions:
        described = _describe(session, directory, None)
        del described["ended_reason"]
        is_running = is_session_running(session.watch_id)
        watches.append({**described, "state": "waiting" if is_running else "between_runs"})
    return watches


def stop_watches(watch_id: str | None) -> list[str]:
    """The ids stopped now; a running one sees it within a second, also when another session started it"""
    if watch_id is None:
        targets = list_sessions(time.time())
    else:
        session = require_session(watch_id)
        targets = [] if session.is_over(time.time()) else [session]
    for session in targets:
        end_session(session.watch_id, ENDED_STOPPED)
    return [session.watch_id for session in targets]


def _is_stopped(session: WatchSession) -> bool:
    saved = load_session(session.watch_id)
    return saved is None or saved.ended_reason is not None


def file_signature(paths) -> tuple:
    """Size and change time of the database files; the -wal file takes new messages first"""
    signature = []
    for path in paths:
        try:
            status = os.stat(path)
            signature.append((status.st_mtime_ns, status.st_size))
        except OSError:
            signature.append(None)
    return tuple(signature)


def find_stale_freshness(database: ChatDatabase) -> dict | None:
    """A signed-out, stuck or closed app receives nothing: waiting on it would be silence that looks like quiet"""
    freshness = describe_freshness(database, is_quiet_included=False)
    return freshness if freshness and freshness["warning"] else None


class ReceivingGuard:
    """Ends a wait that cannot get anything: the warning has to hold, longer for a lost connection"""

    def __init__(self, database: ChatDatabase, waiter: str):
        self.database = database
        self.waiter = waiter
        self.next_check_at = time.monotonic()
        self.next_quiet_check_at = self.next_check_at
        self.warned_since = None
        self.problem = None

    def take_quiet_news(self) -> dict | None:
        """A quiet spell this wait has not been told of yet; only while nothing else is wrong"""
        now = time.monotonic()
        if self.warned_since is not None or now < self.next_quiet_check_at:
            return None
        self.next_quiet_check_at = now + QUIET_CHECK_SECONDS
        quiet = find_quiet_spell(self.database)
        return quiet if quiet and take_news_of(self.waiter, quiet["newest_message_at"]) else None

    def check(self) -> bool:
        """True when the app was looked at this time; raises not_receiving"""
        now = time.monotonic()
        if now < self.next_check_at:
            return False
        freshness = find_stale_freshness(self.database)
        if freshness is None:
            self.warned_since, self.problem, self.next_check_at = None, None, now + SIGN_IN_CHECK_SECONDS
            return True
        # Another problem is counted from its own start
        if freshness["problem"] != self.problem:
            self.warned_since, self.problem = now, freshness["problem"]
        setting = LONGER_HOLD_SETTINGS.get(self.problem)
        must_hold_seconds = read_setting(setting) if setting else SIGN_IN_RECHECK_SECONDS
        if now - self.warned_since >= must_hold_seconds:
            raise ProKaTalkError(
                "not_receiving", freshness["warning"], [next_step_for(freshness)], data={"freshness": freshness})
        self.next_check_at = now + SIGN_IN_RECHECK_SECONDS
        return True


def _collect_burst(watch: MessageWatch, found: list) -> list:
    """Returns once nothing has been added for a moment"""
    started_at = changed_at = time.monotonic()
    count = sum(len(rows) for _, rows in found)
    while True:
        now = time.monotonic()
        if now - changed_at >= BURST_QUIET_SECONDS or now - started_at >= BURST_LONGEST_SECONDS:
            return found
        time.sleep(FILE_CHECK_SECONDS)
        latest = watch.find_new_messages()
        latest_count = sum(len(rows) for _, rows in latest)
        if latest_count > count:
            found, count, changed_at = latest, latest_count, time.monotonic()


def _wait(watch: MessageWatch, database: ChatDatabase, session: WatchSession) -> WatchOutcome | dict | None:
    """What arrived, a quiet spell to tell of, or None when the end time passed or the watch was stopped"""
    guard = ReceivingGuard(database, session.watch_id)
    seen_signature = None
    while not _is_stopped(session):
        # The signature is taken before the query, so a message written during it is seen on the next turn
        signature = file_signature(database.file_paths)
        if signature != seen_signature:
            seen_signature = signature
            found = watch.find_new_messages()
            if found:
                return watch.report(_collect_burst(watch, found))
        if guard.check():
            watch.save_alive()
        quiet = guard.take_quiet_news()
        if quiet:
            watch.save_alive()
            return quiet
        # Wall clock: the end the user was told holds even if the computer slept
        seconds_left = session.ends_at - time.time()
        if seconds_left <= 0:
            break
        time.sleep(min(FILE_CHECK_SECONDS, seconds_left))
    watch.save_alive()
    return None
