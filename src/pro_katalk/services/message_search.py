"""search: messages across chats by text, sender and time. Deleted messages and system events never match."""

from pro_katalk.core.chat_models import DELETED_TYPE_FLAG, OWN_SENDER_NAME, SYSTEM_EVENT_TYPE, ChatMessage
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import does_room_name_contain
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import build_filter, open_database
from pro_katalk.services.chat_reading import DEFAULT_MESSAGE_LIMIT, MESSAGE_SQL, _sqlite_limit, _to_chat_message

SEARCH_LIKE_ESCAPE_CHARACTER = "\\"


def _escape_like_pattern(text: str) -> str:
    escape = SEARCH_LIKE_ESCAPE_CHARACTER
    return text.replace(escape, escape * 2).replace("%", escape + "%").replace("_", escape + "_")


def _sender_condition(sender: str, database: ChatDatabase) -> tuple[str, list[int]]:
    """"me", or everyone whose name contains the text"""
    if sender == OWN_SENDER_NAME:
        return "m.authorId = ?", [database.own_user_id]
    rows = database.connection.execute(
        "SELECT userId, friendNickName, displayName, nickName FROM NTUser"
    ).fetchall()
    user_ids = sorted({row[0] for row in rows if any(name and does_room_name_contain(name, sender) for name in row[1:])})
    if not user_ids:
        raise ProKaTalkError("sender_not_found", "No person's name contains that text", ["Run: pro-katalk members <chat>"])
    return f"m.authorId IN ({', '.join('?' * len(user_ids))})", user_ids


def search_messages(
    query: str,
    chat_selector: str | None = None,
    limit: int = DEFAULT_MESSAGE_LIMIT,
    database: ChatDatabase | None = None,
    sender: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> list[ChatMessage]:
    database = database or open_database()
    condition, filter_parameters = build_filter(database, "m.chatId", "m.sentAt", chat_selector, since, until)
    conditions = [condition, "m.type < ?", "m.type != ?"]
    parameters: list = [*filter_parameters, DELETED_TYPE_FLAG, SYSTEM_EVENT_TYPE]
    if query:
        conditions.append("m.message LIKE ? ESCAPE ?")
        parameters += [f"%{_escape_like_pattern(query)}%", SEARCH_LIKE_ESCAPE_CHARACTER]
    if sender:
        condition, sender_parameters = _sender_condition(sender, database)
        conditions.append(condition)
        parameters += sender_parameters
    rows = database.connection.execute(
        f"{MESSAGE_SQL} WHERE {' AND '.join(conditions)} ORDER BY m.sentAt DESC LIMIT ?",
        (*parameters, _sqlite_limit(limit)),
    ).fetchall()
    return [_to_chat_message(row, database.own_user_id) for row in rows]
