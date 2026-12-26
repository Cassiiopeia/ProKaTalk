"""Which chat, which row and which text message a reaction is for."""

from dataclasses import dataclass

from pro_katalk.core.chat_models import DELETED_FOR_EVERYONE_TYPE_FLAG, DELETED_HERE_STATUS, TEXT_MESSAGE_TYPES
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import MessageLine
from pro_katalk.services.assistant_grants import recall_screen_title
from pro_katalk.services.chat_preferences import SendPreferences, load_chat_preferences
from pro_katalk.services.chat_reading import find_self_chat_id, resolve_chat_id
from pro_katalk.services.chat_selection import pick_room
from pro_katalk.services.room_identity import load_room_directory
from pro_katalk.services.shared_title_proof import HISTORY_LIMIT, load_text_history


@dataclass(frozen=True)
class ReactionTarget:
    chat_id: int
    room_name_for_screen: str | None  # None means the self chat
    history: list[MessageLine]  # text messages oldest first, ending at the newest
    index: int


def _resolve_room(selector: str, database: ChatDatabase, preferences: SendPreferences) -> tuple[int, str | None]:
    """(chat id, name to pick on screen) from a send alias, chat alias, chat id or name"""
    alias = preferences.find_room_alias(selector)
    directory = load_room_directory()
    if directory is None:
        raise ProKaTalkError("database_unavailable", "The chat database cannot be read", ["pro-katalk doctor"])
    if alias and alias.is_self_chat:
        return find_self_chat_id(database), None
    if alias:
        rooms = directory.find_named(alias.title)
        if len(rooms) != 1:
            raise ProKaTalkError(
                "chat_name_ambiguous" if rooms else "chat_not_found",
                "The alias does not name exactly one chat; nothing was changed",
                ["pro-katalk alias list"],
            )
        if rooms[0].chat_id in load_chat_preferences().excluded_chat_ids:
            raise ProKaTalkError("chat_excluded", "This chat is on the exclude list", ["pro-katalk config show"])
        return rooms[0].chat_id, selector
    chat_id = resolve_chat_id(selector, database)
    if chat_id == find_self_chat_id(database):
        return chat_id, None
    room = directory.find_by_id(chat_id)
    if room is None:
        raise ProKaTalkError("chat_not_found", "No chat has this id", ["pro-katalk chats"])
    return chat_id, room.name


def has_no_stored_title(database: ChatDatabase, chat_id: int) -> bool:
    """Untitled groups and team chats: the database has only member names, the screen shows something else"""
    row = database.connection.execute(
        "SELECT coalesce(chatName, ''), linkId, directChatMemberUserId FROM NTChatRoom WHERE chatId = ?", (chat_id,)
    ).fetchone()
    return row is not None and not row[0] and not row[1] and not row[2]


def recall_title_for(database: ChatDatabase, chat_id: int) -> str | None:
    """The screen title proven earlier, only while the database still stores none"""
    title = recall_screen_title(chat_id)
    return title if title and has_no_stored_title(database, chat_id) else None


def resolve_screen_room(
    selector: str, screen_title: str | None, database: ChatDatabase, preferences: SendPreferences
) -> tuple[int, str | None]:
    """A given title replaces the database name only where there is none; the message rows then prove the room"""
    chat_id, room_name = _resolve_room(selector, database, preferences)
    if screen_title is None:
        return chat_id, room_name
    if room_name is None or not has_no_stored_title(database, chat_id):
        raise ProKaTalkError(
            "title_not_needed",
            "--title is only for a chat the database stores no title for; nothing was changed",
            ["Run the same command without --title"],
        )
    return chat_id, screen_title


def pick_verified_room(screen, chat_id: int, room_name: str | None, screen_title: str | None, preferences: SendPreferences):
    """The row to open. With --title the database may not know the title; it must never belong to another chat"""
    try:
        # A title read from the database, or the send alias the user said
        picked = pick_room(screen, room_name, preferences, is_title_only=True)
    except ProKaTalkError as error:
        if error.code in ("chat_not_found", "chat_name_ambiguous") and screen_title is None:
            error.next_steps.append(
                'A team chat or unnamed group shows its own title: add --title "<exact title>" (pro-katalk rooms "<part>")'
            )
        raise
    if screen_title is not None and picked.row.name != screen_title:
        raise ProKaTalkError(
            "chat_not_verified",
            "--title has to be the exact room title; nothing was changed",
            ['Copy it from: pro-katalk rooms "<part>"'],
        )
    is_unknown_title = screen_title is not None and picked.identity is None
    if not is_unknown_title and (picked.identity is None or picked.identity.chat_id != chat_id):
        raise ProKaTalkError(
            "chat_not_verified",
            "The chat on screen could not be matched; nothing was changed",
            ['For a team chat or unnamed group add --title "<exact title>" (pro-katalk rooms "<part>")'],
        )
    return picked


def load_target(
    database: ChatDatabase, chat_id: int, room_name: str | None, log_id: int, purpose: str = "reaction",
    next_step: str = "Ask the user to add this reaction in KakaoTalk",
) -> ReactionTarget:
    """purpose starts the error codes of the command that asks: reaction, edit, delete, reply"""
    found = database.connection.execute(
        "SELECT type, status FROM NTChatMessage WHERE chatId = ? AND logId = ?", (chat_id, log_id)
    ).fetchone()
    if found is None:
        raise ProKaTalkError(
            "message_not_found", "This chat has no message with that log_id", ['pro-katalk read "<chat>"']
        )
    if found[1] == DELETED_HERE_STATUS:
        raise ProKaTalkError(
            f"{purpose}_target_deleted", "That message is already deleted on this computer", [next_step])
    if found[0] & DELETED_FOR_EVERYONE_TYPE_FLAG:
        raise ProKaTalkError(
            f"{purpose}_target_deleted", "That message is already deleted for everyone", ["Tell the user"])
    if found[0] not in TEXT_MESSAGE_TYPES:
        raise ProKaTalkError(
            f"{purpose}_target_unsupported",
            "Only text messages and replies can be found on screen for certain",
            [next_step],
        )
    rows = load_text_history(database, chat_id)
    log_ids = [row[0] for row in rows]
    if log_id not in log_ids:
        raise ProKaTalkError(
            f"{purpose}_target_too_old",
            f"The message is older than the newest {HISTORY_LIMIT} text messages of this chat",
            [next_step],
        )
    history = [line for _, line in rows]
    return ReactionTarget(chat_id, room_name, history, log_ids.index(log_id))
