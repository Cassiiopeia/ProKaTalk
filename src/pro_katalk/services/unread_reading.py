"""Unread rooms with their unread messages. Reading the database marks nothing as read."""

from pro_katalk.core.chat_models import SYSTEM_EVENT_TYPE
from pro_katalk.services.chat_directory import ChatDirectory, open_database
from pro_katalk.services.chat_reading import MESSAGE_SQL, _to_chat_message, exclusion_condition, resolve_chat_id

DEFAULT_UNREAD_ROOM_LIMIT = 20
DEFAULT_UNREAD_PER_ROOM = 30


def list_unread(room_limit: int, per_room: int, chat_selector: str | None = None) -> tuple[list[dict], int]:
    """Newest rooms first, each with its newest unread messages oldest first; and how many rooms have unread.
    With a room only that one is read"""
    database = open_database()
    only_chat_id = None if chat_selector is None else resolve_chat_id(chat_selector, database)
    directory = ChatDirectory(database)
    condition, excluded_parameters = exclusion_condition("chatId")
    rooms = database.connection.execute(
        "SELECT chatId, countOfNewMessage, lastSeenLogId FROM NTChatRoom "
        f"WHERE countOfNewMessage > 0 AND {condition} ORDER BY lastUpdatedAt DESC",
        excluded_parameters,
    ).fetchall()
    if only_chat_id is not None:
        rooms = [room for room in rooms if room[0] == only_chat_id]
    shown = rooms[:room_limit] if room_limit > 0 else rooms
    result = []
    for chat_id, unread_count, last_seen_log_id in shown:
        # The app's own count decides how many; system events and own messages are not counted by it
        message_limit = min(unread_count, per_room) if per_room > 0 else unread_count
        rows = database.connection.execute(
            f"{MESSAGE_SQL} WHERE m.chatId = ? AND m.logId > ? AND m.type != ? AND m.authorId != ? "
            "ORDER BY m.sentAt DESC, m.logId DESC LIMIT ?",
            (chat_id, last_seen_log_id or 0, SYSTEM_EVENT_TYPE, database.own_user_id, message_limit),
        ).fetchall()
        messages = [_to_chat_message(row, database.own_user_id).to_json_dict() for row in reversed(rows)]
        result.append({
            "chat_id": chat_id,
            "chat": directory.room_name(chat_id),
            "unread_count": unread_count,
            "shown_count": len(messages),
            "messages": messages,
        })
    return result, len(rooms)
