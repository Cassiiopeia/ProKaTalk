"""Wait until a new message arrives, asking the database only when its file changed."""

import os
import time
from dataclasses import dataclass

from pro_katalk.core.chat_models import SYSTEM_EVENT_TYPE, cut_long_text
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_reading import MESSAGE_SQL, _to_chat_message, find_self_chat_id, resolve_chat_id
from pro_katalk.services.data_freshness import SIGN_IN_NEXT_STEP, describe_freshness
from pro_katalk.services.reaction_preferences import load_reaction_preferences
from pro_katalk.services.room_filters import list_quiet_chat_ids, list_room_positions
from pro_katalk.services.watch_state import ALL_ROOMS_WAIT, WatchState, load_watch_state, save_watch_state

FILE_CHECK_SECONDS = 1.0
# A burst is returned once: wait for this long without another message, but never past the longest wait
BURST_QUIET_SECONDS = 3.0
BURST_LONGEST_SECONDS = 6.0
# Reading the app window costs more than a file check, so the sign-in state is looked at less often
SIGN_IN_CHECK_SECONDS = 60.0
# One odd reading of the app must not end a long wait: the warning has to come back this much later
SIGN_IN_RECHECK_SECONDS = 10.0
# More than this is left for the next run, which returns at once. One answer stays readable whatever arrived
MESSAGES_PER_ROOM_LIMIT = 50
MESSAGES_PER_ANSWER_LIMIT = 100
ROOMS_PER_ANSWER_LIMIT = 30
# Text budget of one answer (about 5,000 tokens with names and times): the more messages, the shorter each
ANSWER_TEXT_BUDGET = 3000
MESSAGE_TEXT_LIMIT = 200
SHORTEST_TEXT_LIMIT = 30


@dataclass(frozen=True)
class WatchRequest:
    chat_selectors: tuple[str, ...] = ()  # empty means every room
    reply_to_selector: str | None = None
    timeout_seconds: float = 30 * 60
    should_include_own: bool = False
    should_include_muted_and_channels: bool = False


@dataclass(frozen=True)
class WatchOutcome:
    rooms: list[dict]  # empty when nothing is reported
    remaining_rooms: int = 0  # rooms and messages left for the next run
    remaining_messages: int = 0
    missed_rooms: int = 0  # arrived while no run was waiting; counted, not shown
    missed_messages: int = 0


@dataclass(frozen=True)
class WatchedRoom:
    chat_id: int
    newest_log_id: int
    after_log_id: int
    should_include_own: bool


class MessageWatch:
    def __init__(self, request: WatchRequest, database: ChatDatabase, state: WatchState):
        self.request = request
        self.database = database
        self.state = state
        selectors = [request.reply_to_selector] if request.reply_to_selector else list(request.chat_selectors)
        self.named_chat_ids = {resolve_chat_id(selector, database) for selector in selectors}
        # Every message of the chat with yourself is your own, so naming it includes them
        self.own_chat_id = self._find_own_chat_id() if self.named_chat_ids else None
        self.reply_after_log_id = self._find_last_own_log_id() if request.reply_to_selector else 0

    def _find_own_chat_id(self) -> int | None:
        try:
            return find_self_chat_id(self.database)
        except ProKaTalkError:
            return None

    def _find_last_own_log_id(self) -> int:
        chat_id = next(iter(self.named_chat_ids))
        row = self.database.connection.execute(
            "SELECT max(logId) FROM NTChatMessage WHERE chatId = ? AND authorId = ?",
            (chat_id, self.database.own_user_id),
        ).fetchone()
        if not row[0]:
            raise ProKaTalkError(
                "no_message_to_answer",
                "You have not written in this chat on this computer, so there is nothing to be answered",
                ["To wait for any new message: pro-katalk watch --room <chat>"],
            )
        return row[0]

    def _waits(self) -> list[str]:
        if self.request.reply_to_selector:
            return []
        return [str(chat_id) for chat_id in self.named_chat_ids] or [ALL_ROOMS_WAIT]

    def start(self) -> WatchOutcome | None:
        """Remember where each watched room is now. After a long break: move to now and count what came between"""
        positions = list_room_positions(self.database)
        now = time.time()
        missed = None
        if not self.named_chat_ids:
            newest = max((log_id for _, log_id in positions), default=0)
            if self.state.all_rooms_start_log_id is None:
                self.state.all_rooms_start_log_id = newest
            elif not self.state.is_resumable(ALL_ROOMS_WAIT, now):
                missed = self._count_missed(self._watched_rooms())
                self.state.all_rooms_start_log_id = newest
        else:
            # A reply is waited for however long the break was: it starts after the user's own last message
            stale_chat_ids = set() if self.request.reply_to_selector else {
                chat_id for chat_id in self.named_chat_ids
                if chat_id in self.state.reported_log_id_by_chat_id and not self.state.is_resumable(str(chat_id), now)
            }
            if stale_chat_ids:
                missed = self._count_missed([room for room in self._watched_rooms() if room.chat_id in stale_chat_ids])
            for chat_id, newest_log_id in positions:
                if chat_id in stale_chat_ids:
                    self.state.mark_reported(chat_id, newest_log_id)
                elif chat_id in self.named_chat_ids and chat_id not in self.state.reported_log_id_by_chat_id:
                    self.state.mark_reported(chat_id, self.reply_after_log_id or newest_log_id)
        self.save_alive()
        return missed

    def save_alive(self) -> None:
        self.state.mark_alive(self._waits(), time.time())
        save_watch_state(self.state)

    def _count_missed(self, rooms: list["WatchedRoom"]) -> WatchOutcome | None:
        counts = [count for count in (self._count_messages(room) for room in rooms) if count]
        return WatchOutcome([], missed_rooms=len(counts), missed_messages=sum(counts)) if counts else None

    def _watched_rooms(self) -> list[WatchedRoom]:
        """Rooms holding something newer than what was reported"""
        quiet_chat_ids = set()
        if not self.named_chat_ids and not self.request.should_include_muted_and_channels:
            quiet_chat_ids = list_quiet_chat_ids(self.database)
        rooms = []
        for chat_id, newest_log_id in list_room_positions(self.database):
            if self.named_chat_ids and chat_id not in self.named_chat_ids:
                continue
            if chat_id in quiet_chat_ids:
                continue
            reported = self.state.reported_log_id_by_chat_id.get(chat_id, 0)
            if self.named_chat_ids:
                after_log_id = max(reported, self.reply_after_log_id)
            else:
                after_log_id = max(reported, self.state.all_rooms_start_log_id or 0)
            if newest_log_id > after_log_id:
                should_include_own = self.request.should_include_own or chat_id == self.own_chat_id
                rooms.append(WatchedRoom(chat_id, newest_log_id, after_log_id, should_include_own))
        return rooms

    def _message_condition(self, room: WatchedRoom) -> tuple[str, list]:
        condition = "m.chatId = ? AND m.logId > ? AND m.type != ?"
        parameters = [room.chat_id, room.after_log_id, SYSTEM_EVENT_TYPE]
        if not room.should_include_own:
            condition += " AND m.authorId != ?"
            parameters.append(self.database.own_user_id)
        return condition, parameters

    def _count_messages(self, room: WatchedRoom) -> int:
        condition, parameters = self._message_condition(room)
        return self.database.connection.execute(
            f"SELECT count(*) FROM NTChatMessage m WHERE {condition}", parameters
        ).fetchone()[0]

    def find_new_messages(self) -> list[tuple[int, list[tuple]]]:
        """(chat id, rows oldest first), newest rooms first, within the limit of one answer"""
        found = []
        room_left = MESSAGES_PER_ANSWER_LIMIT
        for room in sorted(self._watched_rooms(), key=lambda room: room.newest_log_id, reverse=True):
            if room_left <= 0 or len(found) >= ROOMS_PER_ANSWER_LIMIT:
                break
            condition, parameters = self._message_condition(room)
            rows = self.database.connection.execute(
                f"{MESSAGE_SQL} WHERE {condition} ORDER BY m.logId LIMIT ?",
                (*parameters, min(MESSAGES_PER_ROOM_LIMIT, room_left)),
            ).fetchall()
            if rows:
                found.append((room.chat_id, rows))
                room_left -= len(rows)
        return found

    def report(self, found: list[tuple[int, list[tuple]]]) -> WatchOutcome:
        directory = ChatDirectory(self.database)
        message_count = sum(len(rows) for _, rows in found)
        text_limit = max(SHORTEST_TEXT_LIMIT, min(MESSAGE_TEXT_LIMIT, ANSWER_TEXT_BUDGET // max(message_count, 1)))
        auto_chat_ids = load_reaction_preferences().auto_chat_ids
        rooms = []
        for chat_id, rows in found:
            self.state.mark_reported(chat_id, rows[-1][1])
            messages = [_to_chat_message(row, self.database.own_user_id).to_json_dict() for row in rows]
            rooms.append({
                "chat_id": chat_id,
                "chat": directory.room_name(chat_id),
                "is_auto_reaction_on": chat_id in auto_chat_ids,
                "messages": [cut_long_text(message, text_limit) for message in messages],
            })
        remaining = [count for count in (self._count_messages(room) for room in self._watched_rooms()) if count]
        self.save_alive()
        return WatchOutcome(rooms, remaining_rooms=len(remaining), remaining_messages=sum(remaining))


def _file_signature(paths) -> tuple:
    """Size and change time of the database files; the -wal file takes new messages first"""
    signature = []
    for path in paths:
        try:
            status = os.stat(path)
            signature.append((status.st_mtime_ns, status.st_size))
        except OSError:
            signature.append(None)
    return tuple(signature)


def _find_stale_freshness(database: ChatDatabase) -> dict | None:
    """A signed-out or closed app receives nothing: waiting on it would be silence that looks like quiet"""
    freshness = describe_freshness(database)
    return freshness if freshness and freshness["warning"] else None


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


def watch_for_messages(request: WatchRequest) -> WatchOutcome | None:
    """What arrived (or was missed during a break), or None when the time ran out"""
    database = open_database()
    watch = MessageWatch(request, database, load_watch_state())
    missed = watch.start()
    if missed:
        return missed
    deadline = time.monotonic() + request.timeout_seconds
    next_sign_in_check_at = time.monotonic()
    was_stale = False
    seen_signature = None
    while True:
        # The signature is taken before the query, so a message written during it is seen on the next turn
        signature = _file_signature(database.file_paths)
        if signature != seen_signature:
            seen_signature = signature
            found = watch.find_new_messages()
            if found:
                return watch.report(_collect_burst(watch, found))
        now = time.monotonic()
        if now >= next_sign_in_check_at:
            freshness = _find_stale_freshness(database)
            if freshness and was_stale:
                raise ProKaTalkError(
                    "not_receiving", freshness["warning"], [SIGN_IN_NEXT_STEP], data={"freshness": freshness}
                )
            was_stale = freshness is not None
            watch.save_alive()
            next_sign_in_check_at = now + (SIGN_IN_RECHECK_SECONDS if was_stale else SIGN_IN_CHECK_SECONDS)
        if now >= deadline:
            watch.save_alive()
            return None
        time.sleep(min(FILE_CHECK_SECONDS, max(deadline - now, 0)))
