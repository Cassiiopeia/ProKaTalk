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
    """(chat id, newest message number) of every room that is not excluded"""
    condition, excluded_parameters = exclusion_condition("chatId")
    rows = database.connection.execute(
        f"SELECT chatId, lastLogId FROM NTChatRoom WHERE {condition}", excluded_parameters
    ).fetchall()
    # A pending number is no position: the room counts from its start until the real number replaces it
    return [(chat_id, 0 if log_id == PENDING_LOG_ID else log_id) for chat_id, log_id in rows]
