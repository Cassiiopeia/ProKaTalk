"""assistant wait: ends when a granted room calls the assistant. The reaction goes on before the agent is woken."""

import copy
import sqlite3
import time
from dataclasses import replace

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.assistant_grants import (
    FEATURE_FOLDER,
    Grant,
    delete_grants,
    find_grant,
    load_grants,
    recall_screen_title,
)
from pro_katalk.services.assistant_judging import (
    KIND_CALL,
    KIND_MESSAGE,
    Message,
    Voice,
    is_asking_to_stop,
    may_react_unasked,
    read_voice,
)
from pro_katalk.services.assistant_log import EVENT_OFF, EVENT_REACTION, write_log
from pro_katalk.services.assistant_reading import SCAN_LIMIT, classify, mark_read, take_rows, to_message
from pro_katalk.services.assistant_report import build_report, pick_first
from pro_katalk.services.assistant_windows import close_ended_windows
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_chat_preferences, load_send_preferences
from pro_katalk.services.chat_reading import find_self_chat_id
from pro_katalk.services.message_reacting import ReactRequest, react_to_message
from pro_katalk.services.reaction_target import resolve_screen_room
from pro_katalk.services.screen_lock import lock_without_waiting
from pro_katalk.services.setting_values import read_setting
from pro_katalk.services.watch_running import (
    BURST_LONGEST_SECONDS,
    BURST_QUIET_SECONDS,
    FILE_CHECK_SECONDS,
    ReceivingGuard,
    file_signature,
)

# Shorter than the time an agent's tool call may run: the next wait goes on from the saved place
DEFAULT_WAIT_SECONDS = 9 * 60
# mode all waits for the others to finish talking: (quiet, longest)
ALL_MODE_QUIET_SECONDS = 8.0
ALL_MODE_LONGEST_SECONDS = 30.0
def _find_ended(chat_id: int) -> CommandResult | None:
    """Looked at again before anything is handed over: off and exclude hold at once"""
    if chat_id in load_chat_preferences().excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "This chat is on the exclude list now; nothing is handed over", [])
    if find_grant(chat_id) is None:
        return CommandResult(
            is_ok=True, code="assistant_ended", summary="The assistant is off now: stop waiting",
            next_steps=["Tell the user it ended"])
    return None


def _turn_off_if_asked(grant: Grant, voice: Voice, messages: list[Message]) -> CommandResult | None:
    """The user's "stop" in the room is obeyed by the tool itself, before any agent reads it"""
    if not any(is_asking_to_stop(grant, message, voice) for message in messages):
        return None
    delete_grants([grant.chat_id])
    write_log(EVENT_OFF, grant.chat_id, "asked_in_room")
    return CommandResult(
        is_ok=True, code="assistant_ended", summary="The user asked in the room to stop: the assistant is off there",
        data={"chat_id": grant.chat_id}, next_steps=["Tell the user in one line it is off"])


def _is_chat_with_yourself(database: ChatDatabase, chat_id: int) -> bool:
    try:
        return find_self_chat_id(database) == chat_id
    except (ProKaTalkError, sqlite3.Error):
        return False


def _react_to_call(database: ChatDatabase, grant: Grant, message: Message) -> dict:
    """At once, so the room sees the call was read. A failure is told and never stops the wait"""
    if _is_chat_with_yourself(database, grant.chat_id):
        return {"skipped": "chat_with_yourself"}
    wanted = read_setting("assistant.call_reaction")
    if wanted == "off" or not may_react_unasked(grant, message, read_voice(database, grant.chat_id)):
        return {"skipped": "turned_off" if wanted == "off" else "not_allowed"}
    try:
        result = react_to_message(ReactRequest(
            str(grant.chat_id), message.log_id, None if wanted == "auto" else wanted,
            screen_title=recall_screen_title(grant.chat_id),
        ), is_granted=True, is_window_kept=grant.keep_window)
    except ProKaTalkError as error:
        return {"skipped": error.code}
    except Exception as error:  # noqa: BLE001 — the call must reach the agent whatever the screen did
        return {"skipped": type(error).__name__}
    # A preview here means the room asks first: the token is not for the agent to use
    return {"result": result.code, "reaction": result.data.get("reaction") if result.code == "reacted" else None}


def _collect_following(database: ChatDatabase, chat_id: int, rows: list[tuple], limits: tuple[float, float]):
    """(all rows, or the answer that ends the wait): what goes on being written, until a quiet moment"""
    quiet_seconds, longest_seconds = limits
    started_at = changed_at = time.monotonic()
    rows = list(rows)
    while True:
        more = take_rows(database, chat_id, rows[-1][1])
        if more:
            rows += more
            changed_at = time.monotonic()
        ended = _find_ended(chat_id)
        if ended:
            return ended
        grant, voice = find_grant(chat_id), read_voice(database, chat_id)
        stopped = _turn_off_if_asked(grant, voice, [to_message(row, database) for row in rows])
        if stopped:
            return stopped
        if time.monotonic() - changed_at >= quiet_seconds or time.monotonic() - started_at >= longest_seconds:
            return rows
        time.sleep(FILE_CHECK_SECONDS)


def _handle(database: ChatDatabase, chat_id: int, rows: list[tuple]) -> CommandResult | None:
    """Anything for the assistant in the taken rows? > react > gather what follows > hand it all over"""
    ended = _find_ended(chat_id)
    if ended:
        return ended
    grant, voice = find_grant(chat_id), read_voice(database, chat_id)
    messages = [to_message(row, database) for row in rows]
    stopped = _turn_off_if_asked(grant, voice, messages)
    if stopped:
        return stopped
    kinds = classify(copy.deepcopy(grant), voice, messages)
    if not kinds:
        return None
    called = pick_first(messages, kinds, KIND_CALL)
    reaction = None
    if called:
        reaction = _react_to_call(database, grant, called)
        write_log(EVENT_REACTION, chat_id, reaction.get("result") or reaction.get("skipped", ""),
                  log_id=called.log_id, is_unasked=True)
    limits = (BURST_QUIET_SECONDS, BURST_LONGEST_SECONDS)
    if set(kinds.values()) == {KIND_MESSAGE}:
        limits = (ALL_MODE_QUIET_SECONDS, ALL_MODE_LONGEST_SECONDS)
    gathered = _collect_following(database, chat_id, rows, limits)
    if isinstance(gathered, CommandResult):
        return gathered
    later = [to_message(row, database) for row in gathered]
    own = pick_first(later, classify(copy.deepcopy(grant), voice, later), KIND_CALL)
    if own and own.is_own and (called is None or not called.is_own):
        reaction = _react_to_call(database, grant, own)
        write_log(EVENT_REACTION, chat_id, reaction.get("result") or reaction.get("skipped", ""),
                  log_id=own.log_id, is_unasked=True)
    return build_report(database, chat_id, gathered, reaction)


def _select_grants(chat_id: int | None) -> list[Grant]:
    """An excluded room is not read, on or not"""
    excluded = load_chat_preferences().excluded_chat_ids
    return [
        grant for grant in load_grants().values()
        if (chat_id is None or grant.chat_id == chat_id) and grant.chat_id not in excluded
    ]


class _RoomLocks:
    """One wait per room: what is not marked read yet must not be handed to a second one.
    The system drops them when the process ends, so a cut off wait never blocks the next"""

    def __init__(self):
        self.handles = {}

    def take(self, chat_id: int) -> bool:
        if chat_id not in self.handles:
            folder = resolve_work_folder(FEATURE_FOLDER)
            folder.mkdir(parents=True, exist_ok=True)
            handle = open(folder / f"wait_{chat_id}.lock", "ab")
            try:
                lock_without_waiting(handle)
            except OSError:
                handle.close()
                return False
            self.handles[chat_id] = handle
        return True

    def release(self) -> None:
        while self.handles:
            self.handles.popitem()[1].close()


def _release_after_output(result: CommandResult, locks: _RoomLocks) -> CommandResult:
    """The rooms stay held until what was handed over is marked read"""
    mark = result.after_output
    if mark is None:
        locks.release()
        return result

    def mark_then_release() -> None:
        try:
            mark()
        finally:
            locks.release()

    return replace(result, after_output=mark_then_release)


def wait_for_call(selector: str | None, wait_seconds: int) -> CommandResult:
    """Watch the granted rooms > react to a call > gather what follows > hand it over"""
    # Before anything can refuse: the time may have run out since the last wait
    close_ended_windows()
    locks = _RoomLocks()
    try:
        result = _wait(selector, wait_seconds, locks)
        if result.code == "assistant_ended":
            close_ended_windows()
        return _release_after_output(result, locks)
    except BaseException:
        locks.release()
        raise


def _wait(selector: str | None, wait_seconds: int, locks: _RoomLocks) -> CommandResult:
    database = open_database()
    chat_id = None
    if selector is not None:
        chat_id, _ = resolve_screen_room(selector, None, database, load_send_preferences())
    if not _select_grants(chat_id):
        raise ProKaTalkError(
            "assistant_not_on", "The assistant is not on in that room, or its time is over",
            ['pro-katalk assistant on <chat> --until <HH:MM>'])
    if not any([locks.take(grant.chat_id) for grant in _select_grants(chat_id)]):
        raise ProKaTalkError(
            "assistant_already_waiting", "Another assistant wait is already watching; nothing was done",
            ["Keep that one running"])
    ends_at = time.monotonic() + wait_seconds
    guard = ReceivingGuard(database, "assistant")
    seen_signature = None
    # How far each room was looked at in this run; saved only for what needs no handing over
    looked_up_to: dict[int, int] = {}
    while True:
        # Read every turn: an off or an end is seen within a second
        grants = _select_grants(chat_id)
        if not grants:
            return CommandResult(
                is_ok=True, code="assistant_ended", summary="The assistant is off now: stop waiting",
                next_steps=["Tell the user it ended"])
        signature = file_signature(database.file_paths)
        if signature != seen_signature:
            seen_signature = signature
            for grant in grants:
                if not locks.take(grant.chat_id):
                    continue
                after_log_id = max(grant.seen_log_id, looked_up_to.get(grant.chat_id, 0))
                rows = take_rows(database, grant.chat_id, after_log_id)
                if not rows:
                    continue
                result = _handle(database, grant.chat_id, rows)
                if result:
                    return result
                looked_up_to[grant.chat_id] = rows[-1][1]
                mark_read(grant.chat_id, rows[-1][1])
                # More rows than one take holds: look again without waiting for a change
                if len(rows) == SCAN_LIMIT:
                    seen_signature = None
        guard.check()
        quiet = guard.take_quiet_news()
        if quiet:
            return CommandResult(
                is_ok=True, code="quiet_longer_than_usual", summary=quiet["notice"], data=quiet,
                next_steps=["Tell the user once, then run the same assistant wait again now"])
        if time.monotonic() >= ends_at:
            return CommandResult(
                is_ok=True, code="assistant_still_waiting", summary="No call yet; the assistant is still on",
                data={"rooms": [grant.chat_id for grant in grants]},
                next_steps=["Run the same assistant wait again now, without asking the user"])
        time.sleep(FILE_CHECK_SECONDS)
