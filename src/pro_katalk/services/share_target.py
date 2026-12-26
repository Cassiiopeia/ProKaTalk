"""Which row of the share picker is the room meant: exactly one row, told apart from every room of the same title."""

from pro_katalk.core.chat_models import TEXT_MESSAGE_TYPES
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import ROOM_KIND_DIRECT, ROOM_KIND_SELF, ShareTarget
from pro_katalk.services.room_identity import RoomIdentity


def _newest_text(database: ChatDatabase, chat_id: int) -> str | None:
    """The newest message when it is a text: what a picker row previews"""
    row = database.connection.execute(
        "SELECT type, message FROM NTChatMessage WHERE chatId = ? ORDER BY logId DESC LIMIT 1", (chat_id,)
    ).fetchone()
    return " ".join((row[1] or "").split()) if row and row[0] in TEXT_MESSAGE_TYPES else None


def _listed_count(room: RoomIdentity) -> int | None:
    """What the picker shows next to the name: nothing for one-to-one chats"""
    return None if room.kind == ROOM_KIND_DIRECT else room.member_count


def choose_share_target(
    targets: list[ShareTarget], room: RoomIdentity, rivals: list[RoomIdentity], database: ChatDatabase,
    excluded_chat_ids: frozenset[int],
) -> ShareTarget:
    """Name, self badge and member count > the last message when it is a text > (rooms of one title) something
    no other of them could show. A title the database knows once still has to match: unnamed groups are stored
    under other names than the screen shows"""
    if room.kind == ROOM_KIND_SELF:
        candidates = [target for target in targets if target.is_self and target.name == room.name]
    else:
        candidates = [
            target for target in targets
            if not target.is_self and target.name == room.name and target.member_count == _listed_count(room)
        ]
    newest_text = _newest_text(database, room.chat_id)
    if newest_text:
        candidates = [target for target in candidates if " ".join(target.preview.split()) == newest_text]
    if rivals:
        candidates = _tell_apart(candidates, room, rivals, database, excluded_chat_ids)
    if len(candidates) != 1:
        raise ProKaTalkError(
            "share_target_not_proven",
            "No single row of the share picker is proven to be this room; nothing was shared",
            ["Ask the user to share this in KakaoTalk, or to rename one of the chats with this title"],
            data={"matching_rows": len(candidates)},
        )
    return candidates[0]


def _tell_apart(
    candidates: list[ShareTarget], room: RoomIdentity, rivals: list[RoomIdentity], database: ChatDatabase,
    excluded_chat_ids: frozenset[int],
) -> list[ShareTarget]:
    """A row only counts with something no other room of this title could show"""
    if all(_listed_count(other) != _listed_count(room) for other in rivals):
        return candidates
    # An excluded chat is never read, so its last message cannot be compared
    if any(other.chat_id in excluded_chat_ids for other in rivals):
        return []
    wanted = _newest_text(database, room.chat_id)
    if not wanted or any(_newest_text(database, other.chat_id) == wanted for other in rivals):
        return []
    return [target for target in candidates if " ".join(target.preview.split()) == wanted]
