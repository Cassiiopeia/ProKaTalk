"""Names of rooms and people, and the room filter, shared by the queries over one or every chat."""

from datetime import datetime

from pro_katalk.core.chat_models import UNKNOWN_SENDER_NAME, UNNAMED_CHAT_NAME
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.core.room_name_matching import does_room_name_contain
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import (
    CHAT_SUMMARY_SQL,
    _open_chat_database,
    _to_chat_summary,
    exclusion_condition,
    resolve_chat_id,
)

# A person has several NTUser rows: the first one names them
USER_NAME_SQL = (
    "SELECT coalesce(nullif(friendNickName, ''), nullif(displayName, ''), nullif(nickName, '')) "
    "FROM NTUser WHERE userId = ? ORDER BY rowid LIMIT 1"
)


def open_database() -> ChatDatabase:
    return _open_chat_database()


class ChatDirectory:
    """Looks each room and person up once per command"""

    def __init__(self, database: ChatDatabase):
        self.database = database
        self._room_names: dict[int, str] = {}
        self._user_names: dict[int, str] = {}

    def room_name(self, chat_id: int) -> str:
        if chat_id not in self._room_names:
            row = self.database.connection.execute(f"{CHAT_SUMMARY_SQL} WHERE r.chatId = ?", (chat_id,)).fetchone()
            self._room_names[chat_id] = _to_chat_summary(row, self.database).name if row else UNNAMED_CHAT_NAME
        return self._room_names[chat_id]

    def user_name(self, user_id: int) -> str:
        if user_id == self.database.own_user_id:
            return "me"
        if user_id not in self._user_names:
            row = self.database.connection.execute(USER_NAME_SQL, (user_id,)).fetchone()
            self._user_names[user_id] = (row[0] if row else None) or UNKNOWN_SENDER_NAME
        return self._user_names[user_id]


def find_user_ids(database: ChatDatabase, name_part: str) -> list[int]:
    """Everyone whose friend name, display name or nickname contains the text"""
    rows = database.connection.execute("SELECT userId, friendNickName, displayName, nickName FROM NTUser").fetchall()
    return sorted({row[0] for row in rows if any(name and does_room_name_contain(name, name_part) for name in row[1:])})


def build_filter(
    database: ChatDatabase,
    chat_column: str,
    time_column: str,
    chat_selector: str | None,
    since: str | None = None,
    until: str | None = None,
) -> tuple[str, list]:
    """SQL condition and parameters: excluded chats left out, optionally one chat and a time range"""
    condition, parameters = exclusion_condition(chat_column)
    conditions = [condition]
    if chat_selector is not None:
        conditions.append(f"{chat_column} = ?")
        parameters.append(resolve_chat_id(chat_selector, database))
    since_time, until_time = parse_time_range(since, until)
    for comparison, moment in ((">=", since_time), ("<", until_time)):
        if moment is not None:
            conditions.append(f"{time_column} {comparison} ?")
            parameters.append(int(moment.timestamp()))
    return " AND ".join(conditions), parameters


def describe_moment(epoch_seconds: int | None) -> dict:
    if not epoch_seconds:
        # Unknown, not 1970
        return {"date": None, "time": None}
    moment = datetime.fromtimestamp(epoch_seconds)
    return {"date": f"{moment:%Y-%m-%d}", "time": f"{moment:%H:%M}"}
