"""Which database room a send goes to: the database knows every room, the screen may show only some."""

from dataclasses import dataclass
from datetime import datetime

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import is_same_room_name
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import ROOM_KIND_SELF
from pro_katalk.services.chat_preferences import load_chat_preferences
from pro_katalk.services.chat_reading import (
    CHAT_SUMMARY_SQL,
    SELF_CHAT_ROOM_TYPE,
    _open_chat_database,
    _to_chat_summary,
)

# The first NTUser row of an id is the profile name the app shows
OWN_NAME_SQL = (
    "SELECT coalesce(nullif(friendNickName, ''), nullif(displayName, ''), nullif(nickName, '')) "
    "FROM NTUser WHERE userId = ? ORDER BY rowid LIMIT 1"
)


@dataclass(frozen=True)
class RoomIdentity:
    chat_id: int
    name: str
    kind: str  # direct, group, open or self
    member_count: int
    last_message_at: int  # epoch seconds

    def to_shown_dict(self) -> dict:
        """What the user tells two rooms of one title apart by"""
        moment = datetime.fromtimestamp(self.last_message_at) if self.last_message_at else None
        return {
            "kind": self.kind,
            # 0 in the database means it is not stored
            "member_count": self.member_count or None,
            "last_message_at": f"{moment:%Y-%m-%d %H:%M}" if moment else None,
        }


class RoomDirectory:
    """Every room of the account with the title the screen shows; excluded chats too (names only)"""

    def __init__(self, rooms: list[RoomIdentity]):
        self._rooms = rooms

    def find_named(self, room_name: str) -> list[RoomIdentity]:
        """The same rule as a send: exact titles win, else every title with the same letters"""
        exact_rooms = [room for room in self._rooms if room.name == room_name]
        return exact_rooms or [room for room in self._rooms if is_same_room_name(room.name, room_name)]

    def find_by_id(self, chat_id: int) -> RoomIdentity | None:
        return next((room for room in self._rooms if room.chat_id == chat_id), None)

    def list_others(self, chat_id: int) -> list[RoomIdentity]:
        return [room for room in self._rooms if room.chat_id != chat_id and room.name]

    def find_self(self) -> RoomIdentity | None:
        self_rooms = [room for room in self._rooms if room.kind == ROOM_KIND_SELF]
        return max(self_rooms, key=lambda room: room.last_message_at, default=None)


def _read_rooms(database: ChatDatabase) -> list[RoomIdentity]:
    types_by_chat_id = dict(database.connection.execute("SELECT chatId, type FROM NTChatRoom").fetchall())
    own_row = database.connection.execute(OWN_NAME_SQL, (database.own_user_id,)).fetchone()
    rooms = []
    for row in database.connection.execute(CHAT_SUMMARY_SQL).fetchall():
        summary = _to_chat_summary(row, database)
        is_self = types_by_chat_id.get(summary.chat_id) == SELF_CHAT_ROOM_TYPE
        # The self chat has no title in its row: the screen shows the user's own name
        name = (own_row[0] if own_row else None) or summary.name if is_self else summary.name
        kind = ROOM_KIND_SELF if is_self else summary.kind
        rooms.append(RoomIdentity(summary.chat_id, name, kind, summary.member_count, summary.last_updated_at))
    return rooms


def load_room_directory() -> RoomDirectory | None:
    """None when this computer's database cannot be read: the screen is then the only check"""
    try:
        return RoomDirectory(_read_rooms(_open_chat_database()))
    except Exception:  # noqa: BLE001 — Windows, no Full Disk Access, unknown schema: all mean "cannot tell"
        return None


def find_nickname_room(word: str, directory: RoomDirectory | None) -> RoomIdentity | None:
    """The room of a reading nickname (config chat-alias); None when the word is no nickname or that room's own title"""
    chat_id = load_chat_preferences().chat_id_by_alias.get(word)
    room = directory.find_by_id(chat_id) if directory and chat_id is not None else None
    if room is None or is_same_room_name(room.name, word):
        return None
    if directory.find_named(word):
        raise ProKaTalkError(
            "chat_name_ambiguous",
            "This word is a nickname of one room and the title of another; nothing was done",
            ["Ask the user which one. To drop the nickname: pro-katalk config remove-chat-alias <name>"],
            data={"candidates": [room.name, word]},
        )
    return room
