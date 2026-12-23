"""search: messages across chats by text, sender and time. Deleted messages and system events never match."""

from pro_katalk.core.chat_models import DELETED_TYPE_FLAG, OWN_SENDER_NAME, SYSTEM_EVENT_TYPE, ChatMessage
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_directory import ChatDirectory, build_filter, find_user_ids, open_database
from pro_katalk.services.chat_reading import DEFAULT_MESSAGE_LIMIT, MESSAGE_SQL, _sqlite_limit, _to_chat_message
from pro_katalk.services.reply_source import add_reply_sources

SEARCH_LIKE_ESCAPE_CHARACTER = "\\"


def _escape_like_pattern(text: str) -> str:
    escape = SEARCH_LIKE_ESCAPE_CHARACTER
    return text.replace(escape, escape * 2).replace("%", escape + "%").replace("_", escape + "_")


def _sender_condition(sender: str, database: ChatDatabase) -> tuple[str, list[int]]:
    """"me", or everyone whose name contains the text"""
    if sender == OWN_SENDER_NAME:
        return "m.authorId = ?", [database.own_user_id]
    user_ids = find_user_ids(database, sender)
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


def _neighbor_rows(database: ChatDatabase, chat_id: int, log_id: int, count: int, is_after: bool) -> list[tuple]:
    """Up to count messages right before or after one, in the same room (log ids grow inside a room)"""
    comparison, order = (">", "ASC") if is_after else ("<", "DESC")
    return database.connection.execute(
        f"{MESSAGE_SQL} WHERE m.chatId = ? AND m.logId {comparison} ? AND m.type < ? AND m.type != ? "
        f"ORDER BY m.logId {order} LIMIT ?",
        (chat_id, log_id, DELETED_TYPE_FLAG, SYSTEM_EVENT_TYPE, count),
    ).fetchall()


def describe_matches(matches: list[ChatMessage], context_count: int, database: ChatDatabase | None = None) -> list[dict]:
    """Message dicts with the room name. With context: each match inside its conversation, newest match first"""
    database = database or open_database()
    directory = ChatDirectory(database)
    match_keys = {(match.chat_id, match.log_id) for match in matches}
    shown_keys: set[tuple[int, int]] = set()
    entries = []
    for match in matches:
        around = [match]
        if context_count > 0:
            rows = [
                *_neighbor_rows(database, match.chat_id, match.log_id, context_count, is_after=False),
                *_neighbor_rows(database, match.chat_id, match.log_id, context_count, is_after=True),
            ]
            around += [_to_chat_message(row, database.own_user_id) for row in rows]
        for message in sorted(around, key=lambda item: item.log_id):
            key = (message.chat_id, message.log_id)
            if key in shown_keys:
                continue
            shown_keys.add(key)
            entry = {**message.to_json_dict(), "chat": directory.room_name(message.chat_id)}
            if context_count > 0:
                entry["is_match"] = key in match_keys
            entries.append(entry)
    return add_reply_sources(database, entries)
