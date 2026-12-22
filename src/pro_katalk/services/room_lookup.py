"""Rooms by a name: the room's title, or a person who is in it (group rooms rarely carry the person's name)."""

import plistlib

from pro_katalk.core.room_name_matching import does_room_name_contain
from pro_katalk.services.chat_directory import ChatDirectory, find_user_ids, open_database
from pro_katalk.services.chat_reading import list_chats

# 방 하나에서 보여 줄 일치 인원 수
SHOWN_MEMBER_LIMIT = 3


def _member_ids(plist_bytes: bytes | None) -> set[int]:
    """Read markers list everyone in the room"""
    try:
        return {value for value in plistlib.loads(plist_bytes or b"") if isinstance(value, int)}
    except (plistlib.InvalidFileException, ValueError, TypeError):
        return set()


def find_chats(name_part: str, limit: int) -> list[dict]:
    """Newest first: rooms whose title matches, and rooms a matching person is in"""
    database = open_database()
    directory = ChatDirectory(database)
    # 본인 이름이 걸리면 모든 방이 나오므로 제외
    user_ids = set(find_user_ids(database, name_part)) - {database.own_user_id}
    members_by_chat_id = {
        chat_id: _member_ids(watermark_keys) | {direct_member_user_id}
        for chat_id, watermark_keys, direct_member_user_id in database.connection.execute(
            "SELECT chatId, watermarkKeys, directChatMemberUserId FROM NTChatRoom"
        )
    }
    found = []
    for chat in list_chats(0, database):
        matched_ids = members_by_chat_id.get(chat.chat_id, set()) & user_ids
        if not matched_ids and not does_room_name_contain(chat.name, name_part):
            continue
        matched_names = sorted({directory.user_name(user_id) for user_id in matched_ids})[:SHOWN_MEMBER_LIMIT]
        found.append({**chat.to_json_dict(), "matched_members": matched_names})
        if 0 < limit <= len(found):
            break
    return found
