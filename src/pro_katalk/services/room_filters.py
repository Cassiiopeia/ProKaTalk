"""Which rooms are worth telling the user about: not excluded, not muted, not a channel."""

from pro_katalk.core.chat_models import PENDING_LOG_ID
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import exclusion_condition

# NTUser.userType of a KakaoTalk channel (business account)
CHANNEL_USER_TYPE = 1


def list_quiet_chat_ids(database: ChatDatabase) -> set[int]:
    """Muted rooms (open chats keep the switch on their link) and channels"""
    rows = database.connection.execute(
        "SELECT r.chatId FROM NTChatRoom r "
        "LEFT JOIN NTOpenLink l ON l.linkId = r.linkId AND r.linkId != 0 "
        "LEFT JOIN NTUser u ON u.rowid = (SELECT min(rowid) FROM NTUser WHERE userId = r.directChatMemberUserId) "
        "AND r.directChatMemberUserId != 0 "
        "WHERE r.pushAlert = 0 OR l.pushAlert = 0 OR u.userType = ?",
        (CHANNEL_USER_TYPE,),
    ).fetchall()
    return {row[0] for row in rows}


def list_room_positions(database: ChatDatabase) -> list[tuple[int, int]]:
    """(chat id, newest delivered message number) of every room that is not excluded"""
    condition, excluded_parameters = exclusion_condition("r.chatId")
    # An unsent row's number is no position: the newest delivered one stands in until it has its own
    return database.connection.execute(
        "SELECT r.chatId, CASE WHEN r.lastLogId = ? THEN coalesce("
        "(SELECT max(m.logId) FROM NTChatMessage m WHERE m.chatId = r.chatId AND m.logId != ?), 0) "
        f"ELSE r.lastLogId END FROM NTChatRoom r WHERE {condition}",
        (PENDING_LOG_ID, PENDING_LOG_ID, *excluded_parameters),
    ).fetchall()
