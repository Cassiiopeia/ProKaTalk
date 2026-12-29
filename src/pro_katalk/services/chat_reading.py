"""Read-only chat queries: list chats and read one chat's messages."""

import plistlib

from pro_katalk.core.chat_models import (
    CHAT_KIND_DIRECT,
    CHAT_KIND_GROUP,
    CHAT_KIND_OPEN,
    DELETED_MESSAGE_TEXT,
    OWN_SENDER_NAME,
    PENDING_LOG_ID,
    SYSTEM_EVENT_TYPE,
    UNKNOWN_SENDER_NAME,
    UNNAMED_CHAT_NAME,
    ChatMessage,
    ChatSummary,
    is_deleted_type,
    label_message_type,
)
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.core.room_name_matching import does_room_name_contain, is_same_room_name
from pro_katalk.core.system_events import describe_system_event
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.platform_selection import select_chat_database_provider
from pro_katalk.services.chat_preferences import is_chat_id_text, load_chat_preferences, load_send_preferences
from pro_katalk.services.deleted_here import hide_deleted_here

DEFAULT_CHAT_LIMIT = 30
DEFAULT_MESSAGE_LIMIT = 50
AMBIGUOUS_CHAT_CANDIDATE_LIMIT = 10
# Member names shown for a group without a title
UNTITLED_GROUP_NAME_LIMIT = 4

# Room name: own title > open chat link name > the other person's name (direct chats)
# Untitled groups are named after their members in _member_names_label
CHAT_SUMMARY_SQL = """
SELECT r.chatId, r.linkId, r.directChatMemberUserId, r.activeMembersCount, r.countOfNewMessage,
       r.lastUpdatedAt,
       coalesce(nullif(r.chatName, ''), nullif(l.linkName, ''), nullif(u.friendNickName, ''),
                nullif(u.displayName, ''), nullif(u.nickName, '')) AS room_name,
       r.displayMemberIds, r.favorite, r.pin
FROM NTChatRoom r
LEFT JOIN NTOpenLink l ON l.linkId = r.linkId AND r.linkId != 0
LEFT JOIN NTUser u ON u.rowid = (SELECT min(rowid) FROM NTUser WHERE userId = r.directChatMemberUserId)
    AND r.directChatMemberUserId != 0
"""
# One NTUser row per userId (a user can have several rows: a join on userId alone repeats every message)
# Sender name: friend nickname > display name > nickname
MESSAGE_SQL = """
SELECT m.chatId, m.logId, m.authorId, m.type, m.message, m.sentAt,
       coalesce(nullif(u.friendNickName, ''), nullif(u.displayName, ''), nullif(u.nickName, '')) AS sender_name
FROM NTChatMessage m
LEFT JOIN NTUser u ON u.rowid = (SELECT min(rowid) FROM NTUser WHERE userId = m.authorId)
"""


def _open_chat_database() -> ChatDatabase:
    database = select_chat_database_provider().open_chat_database()
    hide_deleted_here(database.connection)
    return database


def _classify_chat_kind(link_id: int, direct_member_user_id: int) -> str:
    if link_id:
        return CHAT_KIND_OPEN
    return CHAT_KIND_DIRECT if direct_member_user_id else CHAT_KIND_GROUP


def exclusion_condition(column_name: str) -> tuple[str, list[int]]:
    """SQL condition and parameters that keep excluded chats out of a query."""
    excluded_chat_ids = sorted(load_chat_preferences().excluded_chat_ids)
    if not excluded_chat_ids:
        return "1 = 1", []
    return f"{column_name} NOT IN ({', '.join('?' * len(excluded_chat_ids))})", excluded_chat_ids


def read_member_ids(member_ids_plist: bytes | None) -> list[int]:
    """NTChatRoom.displayMemberIds; empty when there is none or it cannot be read"""
    if not member_ids_plist:
        return []
    try:
        return [member_id for member_id in plistlib.loads(member_ids_plist) if isinstance(member_id, int)]
    except (plistlib.InvalidFileException, ValueError, TypeError):
        return []


def _member_names_label(database: ChatDatabase, member_ids_plist: bytes | None) -> str | None:
    """Names of the shown members of an untitled group, as the app lists them (own name left out)"""
    member_ids = read_member_ids(member_ids_plist)
    names = []
    for member_id in member_ids:
        if member_id == database.own_user_id:
            continue
        found = database.connection.execute(
            "SELECT coalesce(nullif(friendNickName, ''), nullif(displayName, ''), nullif(nickName, '')) "
            "FROM NTUser WHERE userId = ?",
            (member_id,),
        ).fetchone()
        if found and found[0]:
            names.append(found[0])
    if not names:
        return None
    shown_names = names[:UNTITLED_GROUP_NAME_LIMIT]
    hidden_count = len(names) - len(shown_names)
    return ", ".join(shown_names) + (f" +{hidden_count}" if hidden_count else "")


def _to_chat_summary(row: tuple, database: ChatDatabase) -> ChatSummary:
    chat_id, link_id, direct_member_user_id, member_count, unread_count, last_updated_at = row[:6]
    room_name, member_ids, is_favorite, pin_order = row[6:]
    kind = _classify_chat_kind(link_id or 0, direct_member_user_id or 0)
    if not room_name and kind == CHAT_KIND_GROUP:
        room_name = _member_names_label(database, member_ids)
    return ChatSummary(
        chat_id=chat_id,
        kind=kind,
        name=room_name or UNNAMED_CHAT_NAME,
        member_count=member_count or 0,
        unread_count=unread_count or 0,
        last_updated_at=last_updated_at or 0,
        is_favorite=bool(is_favorite),
        # -1 means not pinned, 0 and up is the pin order
        is_pinned=pin_order is not None and pin_order >= 0,
    )


def _to_chat_message(row: tuple, own_user_id: int) -> ChatMessage:
    chat_id, log_id, author_id, type_code, message_text, sent_at, sender_name = row
    is_own_message = author_id == own_user_id
    return ChatMessage(
        chat_id=chat_id,
        log_id=log_id,
        sender_name=OWN_SENDER_NAME if is_own_message else (sender_name or UNKNOWN_SENDER_NAME),
        is_own_message=is_own_message,
        type_label=label_message_type(type_code),
        text=_readable_text(type_code, message_text),
        sent_at=sent_at or 0,
        is_unsent=log_id == PENDING_LOG_ID,
    )


def _readable_text(type_code: int, message_text: str | None) -> str:
    """A deleted message keeps its old text in the row: never return it. System events are stored as JSON"""
    if is_deleted_type(type_code):
        return DELETED_MESSAGE_TEXT
    if type_code == SYSTEM_EVENT_TYPE:
        return describe_system_event(message_text)
    return message_text or ""


def _sqlite_limit(limit: int) -> int:
    """SQLite uses a negative LIMIT for an unbounded query."""
    return limit if limit > 0 else -1


def list_chats(limit: int = DEFAULT_CHAT_LIMIT, database: ChatDatabase | None = None) -> list[ChatSummary]:
    database = database or _open_chat_database()
    condition, excluded_parameters = exclusion_condition("r.chatId")
    rows = database.connection.execute(
        f"{CHAT_SUMMARY_SQL} WHERE {condition} ORDER BY r.lastUpdatedAt DESC LIMIT ?",
        (*excluded_parameters, _sqlite_limit(limit)),
    ).fetchall()
    return [_to_chat_summary(row, database) for row in rows]


# NTChatRoom.type of the user's own chat (seen on macOS KakaoTalk)
SELF_CHAT_ROOM_TYPE = 5


def find_self_chat_id(database: ChatDatabase | None = None) -> int:
    """The user's own chat ("chat with myself"), which has no name to search for"""
    database = database or _open_chat_database()
    row = database.connection.execute(
        "SELECT chatId FROM NTChatRoom WHERE type = ? ORDER BY lastUpdatedAt DESC LIMIT 1", (SELF_CHAT_ROOM_TYPE,)
    ).fetchone()
    if row is None:
        raise ProKaTalkError("chat_not_found", "No chat with yourself was found", ["Run: pro-katalk chats"])
    return row[0]


def resolve_chat_id(chat_selector: str, database: ChatDatabase) -> int:
    """Alias or chat id used as is; otherwise a name part that must match exactly one chat."""
    if not chat_selector.strip():
        raise ProKaTalkError("chat_missing", "The chat name is empty", ["Run: pro-katalk chats"])
    preferences = load_chat_preferences()
    chat_id = preferences.chat_id_by_alias.get(chat_selector)
    if chat_id is None and is_chat_id_text(chat_selector):
        chat_id = int(chat_selector)
    send_alias = load_send_preferences().find_room_alias(chat_selector) if chat_id is None else None
    if send_alias and send_alias.is_self_chat:
        chat_id = find_self_chat_id(database)
    if chat_id is not None:
        if chat_id in preferences.excluded_chat_ids:
            raise ProKaTalkError(
                "chat_excluded",
                "This chat is on the exclude list",
                ["Only if the user asks to read it again: pro-katalk config include <chat_id>"],
            )
        return chat_id
    condition, excluded_parameters = exclusion_condition("chatId")
    rows = database.connection.execute(
        f"SELECT * FROM ({CHAT_SUMMARY_SQL}) WHERE {condition} ORDER BY lastUpdatedAt DESC", excluded_parameters
    ).fetchall()
    matched_rows = _match_chat_names(rows, chat_selector)
    _refuse_excluded_title(chat_selector, rows, preferences.excluded_chat_ids, database)
    if send_alias:
        # The alias stands for one exact title; a room titled like the alias itself makes the word unclear
        titled_like_alias = [row for row in rows if row[6] == chat_selector and row[6] != send_alias.title]
        matched_rows = [row for row in rows if row[6] == send_alias.title] + titled_like_alias
    if not matched_rows:
        # Untitled groups carry no name in the table: match the member names that chats lists
        matched_rows = _match_chat_names(_name_untitled_groups(rows, database), chat_selector)
    if not matched_rows:
        raise ProKaTalkError("chat_not_found", "No chat name contains that text", ["Run: pro-katalk chats"])
    if len(matched_rows) > 1:
        raise ProKaTalkError(
            "chat_name_ambiguous",
            f"{len(matched_rows)} chats match; pass the chat id instead",
            ["Ask the user which one, then pass its chat id"],
            data={"candidates": [{"chat_id": row[0], "name": row[6]} for row in matched_rows[:AMBIGUOUS_CHAT_CANDIDATE_LIMIT]]},
        )
    return matched_rows[0][0]


def list_excluded_rooms(database: ChatDatabase) -> list[tuple[int, str]]:
    """(chat id, name) of the rooms left out: names only, no message is read"""
    excluded_chat_ids = load_chat_preferences().excluded_chat_ids
    rows = database.connection.execute(f"SELECT * FROM ({CHAT_SUMMARY_SQL})").fetchall()
    excluded_rows = [row for row in rows if row[0] in excluded_chat_ids]
    named = [row for row in excluded_rows if row[6]] + _name_untitled_groups(excluded_rows, database)
    return [(row[0], row[6]) for row in named]


def _refuse_excluded_title(
    chat_selector: str, readable_rows: list[tuple], excluded_chat_ids: frozenset[int], database: ChatDatabase
) -> None:
    """An excluded room's own title must not fall through to another room that only resembles it"""
    if not excluded_chat_ids:
        return
    # A send alias stands for its title here too: its word must not be read as part of another room's name
    alias = load_send_preferences().find_room_alias(chat_selector)
    is_excluded_self = bool(alias and alias.is_self_chat) and find_self_chat_id(database) in excluded_chat_ids
    meant_title = alias.title if alias and not alias.is_self_chat else chat_selector
    rows = database.connection.execute(f"SELECT * FROM ({CHAT_SUMMARY_SQL})").fetchall()
    excluded_rows = [row for row in rows if row[0] in excluded_chat_ids]
    excluded_rows = [row for row in excluded_rows if row[6]] + _name_untitled_groups(excluded_rows, database)
    if not is_excluded_self and not any(is_same_room_name(row[6], meant_title) for row in excluded_rows):
        return
    same_title_rows = [] if is_excluded_self else [row for row in readable_rows if is_same_room_name(row[6] or "", meant_title)]
    if not same_title_rows:
        raise ProKaTalkError(
            "chat_excluded",
            "This chat is on the exclude list",
            ["Only if the user asks to read it again: pro-katalk config include <chat_id>"],
        )
    raise ProKaTalkError(
        "chat_name_ambiguous",
        "An excluded chat has this title too; pass the chat id instead",
        ["Ask the user which one, then pass its chat id"],
        data={"candidates": [{"chat_id": row[0], "name": row[6]} for row in same_title_rows[:AMBIGUOUS_CHAT_CANDIDATE_LIMIT]]},
    )


def _name_untitled_groups(rows: list[tuple], database: ChatDatabase) -> list[tuple]:
    """Summary rows of the untitled groups with the listed member names filled in"""
    named_rows = []
    for row in rows:
        if not row[6] and _classify_chat_kind(row[1] or 0, row[2] or 0) == CHAT_KIND_GROUP:
            named_rows.append((*row[:6], _member_names_label(database, row[7]), *row[7:]))
    return named_rows


def _match_chat_names(rows: list[tuple], chat_selector: str) -> list[tuple]:
    """Exact name first, else every name containing the same letters (SQL LIKE cannot fold styled letters)."""
    named_rows = [row for row in rows if row[6]]
    exact_rows = [row for row in named_rows if row[6] == chat_selector]
    return exact_rows or [row for row in named_rows if does_room_name_contain(row[6], chat_selector)]


def _chat_conditions(chat_selector: str, since: str | None, until: str | None, database: ChatDatabase):
    conditions, parameters = ["m.chatId = ?"], [resolve_chat_id(chat_selector, database)]
    since_time, until_time = parse_time_range(since, until)
    if since_time is not None:
        conditions.append("m.sentAt >= ?")
        parameters.append(int(since_time.timestamp()))
    if until_time is not None:
        conditions.append("m.sentAt < ?")
        parameters.append(int(until_time.timestamp()))
    return " AND ".join(conditions), parameters


def read_messages(
    chat_selector: str,
    limit: int = DEFAULT_MESSAGE_LIMIT,
    since: str | None = None,
    until: str | None = None,
    database: ChatDatabase | None = None,
) -> list[ChatMessage]:
    database = database or _open_chat_database()
    condition, parameters = _chat_conditions(chat_selector, since, until, database)
    return _newest_messages(database, condition, parameters, limit)


def _newest_messages(database: ChatDatabase, condition: str, parameters: list, limit: int) -> list[ChatMessage]:
    """limit 0 or less means all of them."""
    rows = database.connection.execute(
        f"{MESSAGE_SQL} WHERE {condition} ORDER BY m.sentAt DESC, m.logId DESC LIMIT ?",
        (*parameters, _sqlite_limit(limit)),
    ).fetchall()
    # Newest rows were fetched; return them oldest first so they read like a chat
    return [_to_chat_message(row, database.own_user_id) for row in reversed(rows)]


def read_chat(
    chat_selector: str, limit: int, since: str | None, until: str | None
) -> tuple[str, list[ChatMessage], int]:
    """The chat's name, its newest messages oldest first, and how many match in all."""
    database = _open_chat_database()
    condition, parameters = _chat_conditions(chat_selector, since, until, database)
    total = database.connection.execute(f"SELECT count(*) FROM NTChatMessage m WHERE {condition}", parameters).fetchone()[0]
    row = database.connection.execute(f"{CHAT_SUMMARY_SQL} WHERE r.chatId = ?", parameters[:1]).fetchone()
    name = _to_chat_summary(row, database).name if row else UNNAMED_CHAT_NAME
    return name, _newest_messages(database, condition, parameters, limit), total


def stream_messages(chat_selector: str, since: str | None = None, until: str | None = None):
    """Every message of one chat, oldest first, fetched as it is consumed (errors raise here, not later)."""
    database = _open_chat_database()
    condition, parameters = _chat_conditions(chat_selector, since, until, database)
    cursor = database.connection.execute(f"{MESSAGE_SQL} WHERE {condition} ORDER BY m.sentAt, m.logId", parameters)
    return (_to_chat_message(row, database.own_user_id) for row in cursor)
