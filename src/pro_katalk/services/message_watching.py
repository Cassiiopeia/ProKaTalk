"""What is new in the watched rooms: from where each one counts, and what one answer shows."""

import time
from dataclasses import dataclass

from pro_katalk.core.chat_models import PENDING_LOG_ID, SYSTEM_EVENT_TYPE, cut_long_text
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import ChatDirectory
from pro_katalk.services.chat_reading import MESSAGE_SQL, _to_chat_message, find_self_chat_id, resolve_chat_id
from pro_katalk.services.room_filters import list_quiet_chat_ids, list_room_positions
from pro_katalk.services.speaking_styles import describe_room_style, load_speaking_styles, read_room_facts
from pro_katalk.services.watch_state import ALL_ROOMS_WAIT, WatchState, save_watch_state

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
            "SELECT max(logId) FROM NTChatMessage WHERE chatId = ? AND authorId = ? AND logId != ?",
            (chat_id, self.database.own_user_id, PENDING_LOG_ID),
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
        # A pending row reported once would put every later message behind it
        condition = "m.chatId = ? AND m.logId > ? AND m.logId != ? AND m.type != ?"
        parameters = [room.chat_id, room.after_log_id, PENDING_LOG_ID, SYSTEM_EVENT_TYPE]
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
        styles = load_speaking_styles()
        rooms = []
        for chat_id, rows in found:
            self.state.mark_reported(chat_id, rows[-1][1])
            messages = [_to_chat_message(row, self.database.own_user_id).to_json_dict() for row in rows]
            style = describe_room_style(read_room_facts(directory, chat_id), styles)
            rooms.append({
                "chat_id": chat_id,
                "chat": directory.room_name(chat_id),
                "style": style,
                "messages": [cut_long_text(message, text_limit) for message in messages],
            })
        remaining = self.count_unreported()
        self.save_alive()
        return WatchOutcome(rooms, remaining_rooms=len(remaining), remaining_messages=sum(remaining))

    def count_unreported(self) -> list[int]:
        """Per room holding something not reported yet, how many messages"""
        return [count for count in (self._count_messages(room) for room in self._watched_rooms()) if count]

