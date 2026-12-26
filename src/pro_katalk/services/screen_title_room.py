"""send --chat-id --title: a chat the database stores no title for, picked by its on-screen title.
The message rows of the opened window then have to prove it is that chat, before anything goes into it."""

from dataclasses import replace

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ChatScreen
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import SendPreferences
from pro_katalk.services.chat_selection import PickedRoom
from pro_katalk.services.reaction_target import pick_verified_room, resolve_screen_room
from pro_katalk.services.room_identity import load_room_directory
from pro_katalk.services.shared_title_proof import ScreenTitleProof


def pick_room_by_screen_title(
    screen: ChatScreen, chat_id: int, title: str, preferences: SendPreferences
) -> PickedRoom:
    database = open_database()
    resolved_id, room_name = resolve_screen_room(str(chat_id), title, database, preferences)
    picked = pick_verified_room(screen, resolved_id, room_name, title, preferences)
    directory = load_room_directory()
    room = directory.find_by_id(resolved_id) if directory else None
    if room is None:
        raise ProKaTalkError(
            "chat_id_unknown", "No chat has this id; nothing was sent", ["Take the id from: pro-katalk chats"])
    proof = ScreenTitleProof(open_database, resolved_id)
    proof.ensure_provable()
    return replace(picked, identity=replace(room, name=title), shared_title_proof=proof)
