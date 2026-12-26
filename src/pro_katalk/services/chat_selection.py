"""Which one room a send means: a title, a registered alias or the chat with yourself, or nothing at all."""

from dataclasses import dataclass
from difflib import SequenceMatcher

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import is_same_room_name, reduce_to_comparison_key, reduce_to_letters
from pro_katalk.platform.chat_screen import ROOM_KIND_DIRECT, ROOM_KIND_SELF, ChatRow, ChatScreen
from pro_katalk.services.chat_preferences import RoomAlias, SendPreferences, load_chat_preferences
from pro_katalk.services.chat_reading import _open_chat_database
from pro_katalk.services.room_cache import load_cached_room_names
from pro_katalk.services.room_identity import RoomDirectory, RoomIdentity, load_room_directory
from pro_katalk.services.shared_title_proof import SharedTitleProof

CANDIDATE_LIMIT = 5
# Shortest search that still narrows the list when the typed name finds nothing
FALLBACK_QUERY_LENGTH = 2


@dataclass(frozen=True)
class PickedRoom:
    row: ChatRow
    identity: RoomIdentity | None  # None when the database cannot tell which room this is
    alias: RoomAlias | None
    should_always_confirm: bool
    shared_title_proof: SharedTitleProof | None = None  # set when the window has to prove the room before a send


def _find_rows(screen: ChatScreen, chat_name: str) -> list[ChatRow]:
    """Rows to choose from: the search hits, or a shorter search when none has the same letters."""
    letters = reduce_to_letters(chat_name)
    rows = screen.search_chat_rows(chat_name)
    has_matching_name = any(is_same_room_name(chat_name, row.name) for row in rows)
    if not has_matching_name and len(letters) >= FALLBACK_QUERY_LENGTH:
        # KakaoTalk search is literal: a missing space or an extra mark finds nothing
        rows = screen.search_chat_rows(letters[:FALLBACK_QUERY_LENGTH])
    return rows


def _find_matching_names(rows: list[ChatRow], chat_name: str) -> list[str]:
    """Every name with the same comparison key, on screen or cached: the screen search cannot find styled letters."""
    screen_names = [row.name for row in rows if is_same_room_name(chat_name, row.name)]
    cached_names = [name for name in load_cached_room_names() if is_same_room_name(chat_name, name)]
    # The same room is in both lists; two rooms sharing one name show up twice within a list
    return screen_names + [name for name in cached_names if name not in screen_names]


def _match_rows(screen: ChatScreen, chat_name: str, rows: list[ChatRow]) -> tuple[list[ChatRow], list[str]]:
    """Exact names first, else the one name with the same letters. Returns matched rows and ambiguous names.

    Without the full room list only exact names count: a room that is not open could be the one meant.
    """
    exact_rows = [row for row in rows if row.name == chat_name]
    if exact_rows:
        return exact_rows, [row.name for row in exact_rows]
    if not screen.can_list_unopened_rooms:
        return [], []
    names = _find_matching_names(rows, chat_name)
    if len(names) != 1:
        return [], names
    matched_rows = [row for row in rows if row.name == names[0]]
    # Search again with the real spelling when only the cache knew it
    matched_rows = matched_rows or [row for row in screen.search_chat_rows(names[0]) if row.name == names[0]]
    return matched_rows, [row.name for row in matched_rows]


def _closest_names(names: list[str], chat_name: str) -> list[str]:
    key = reduce_to_comparison_key(chat_name)

    def closeness(name: str) -> float:
        return SequenceMatcher(None, key, reduce_to_comparison_key(name)).ratio()

    return sorted(set(names), key=closeness, reverse=True)[:CANDIDATE_LIMIT]


def _pick_titled_chat(screen: ChatScreen, chat_name: str, preferences: SendPreferences) -> ChatRow:
    rows = _find_rows(screen, chat_name)
    matched_rows, matched_names = _match_rows(screen, chat_name, rows)
    if len(matched_rows) == 1:
        return matched_rows[0]
    if len(matched_names) > 1:
        raise ProKaTalkError(
            "chat_name_ambiguous",
            f"{len(matched_names)} chats match this name; nothing was sent",
            ["Ask the user which one, then send with the exact name"],
            data={"candidates": matched_names},
        )
    cached_names = load_cached_room_names()
    raise ProKaTalkError(
        "chat_not_found",
        "No chat has this name; nothing was sent",
        ["Ask the user which candidate they mean, then send with that name"]
        + ([] if cached_names else [screen.missing_room_next_step]),
        data={"candidates": _closest_names(cached_names or [row.name for row in rows], chat_name)},
    )


def _pick_aliased_chat(screen: ChatScreen, chat_name: str, alias: RoomAlias) -> ChatRow:
    """The one room with exactly the alias's title, and no other room that is called like the alias itself."""
    rival_names = [name for name in _find_matching_names(screen.search_chat_rows(chat_name), chat_name) if name != alias.title]
    # Searched last: a searching screen can only open rows of its latest search
    rows = [row for row in _find_rows(screen, alias.title) if row.name == alias.title]
    if len(rows) > 1 or (rows and rival_names):
        raise ProKaTalkError(
            "chat_name_ambiguous",
            "More than one room could be meant; nothing was sent",
            ["Ask the user which one. If another room is called like this alias, rename the alias"],
            data={"candidates": [row.name for row in rows] + rival_names},
        )
    if not rows:
        raise ProKaTalkError(
            "chat_not_found",
            "No room has the title saved for this alias; nothing was sent",
            [screen.missing_room_next_step, "If the room was renamed: ask the user, then pro-katalk alias add --replace"],
            data={"alias": chat_name, "title": alias.title},
        )
    return rows[0]


def _refuse_shared_title(directory: RoomDirectory, names: list[str]) -> RoomIdentity | None:
    """The screen can show one of two rooms of one title: the database counts them all"""
    rooms = {room.chat_id: room for name in names for room in directory.find_named(name)}
    if len(rooms) > 1:
        next_steps = ["Ask the user which room they mean; rooms with one title cannot be told apart on screen"]
        if any(room.kind == ROOM_KIND_SELF for room in rooms.values()):
            next_steps.append("For the chat with yourself: pro-katalk send --me, or an alias added with --me")
        next_steps.append("On macOS, once they say which: pro-katalk send --chat-id <id> (sends only if the window proves it)")
        raise ProKaTalkError(
            "chat_name_ambiguous",
            f"{len(rooms)} chats have this title; nothing was sent",
            next_steps,
            data={
                "candidates": [{"chat_id": room.chat_id, "name": room.name, **room.to_shown_dict()} for room in rooms.values()]
            },
        )
    return next(iter(rooms.values()), None)


def _pick_self_chat(screen: ChatScreen, preferences: SendPreferences) -> ChatRow:
    row = screen.find_self_chat_row(preferences.self_chat_name)
    if row is None:
        next_step = "Pin it, then run again" if screen.can_list_unopened_rooms else screen.missing_room_next_step
        raise ProKaTalkError("self_chat_not_found", "The self chat was not found; nothing was sent", [next_step])
    return row


def _find_nickname_room_id(chat_name: str, directory: RoomDirectory | None) -> int | None:
    """The room of a reading nickname (config chat-alias); None when the word is that room's own title"""
    read_preferences = load_chat_preferences()
    chat_id = read_preferences.chat_id_by_alias.get(chat_name)
    room = directory.find_by_id(chat_id) if directory and chat_id is not None else None
    if room is None or is_same_room_name(room.name, chat_name):
        return None
    if chat_id in read_preferences.excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "This chat is on the exclude list; nothing was sent", ["pro-katalk config show"])
    if directory.find_named(chat_name):
        raise ProKaTalkError(
            "chat_name_ambiguous",
            "This word is a nickname of one room and the title of another; nothing was sent",
            ["Ask the user which one. To drop the nickname: pro-katalk config remove-chat-alias <name>"],
            data={"candidates": [room.name, chat_name]},
        )
    return chat_id


def pick_room(
    screen: ChatScreen, chat_name: str | None, preferences: SendPreferences, is_title_only: bool = False
) -> PickedRoom:
    """Self chat (None or a self alias) > alias > nickname > title; a title shared by two rooms is refused.
    is_title_only: the name is a title from the database, never looked up as a nickname"""
    alias = preferences.find_room_alias(chat_name) if chat_name is not None else None
    directory = load_room_directory()
    if chat_name is not None and alias is None and not is_title_only:
        nickname_room_id = _find_nickname_room_id(chat_name, directory)
        if nickname_room_id is not None:
            return pick_room_by_chat_id(screen, nickname_room_id, preferences)
    if chat_name is None or (alias and alias.is_self_chat):
        row = _pick_self_chat(screen, preferences)
        identity = directory.find_self() if directory else None
    else:
        if directory:
            # Before anything moves on screen: the database already knows a shared title
            _refuse_shared_title(directory, [alias.title if alias else chat_name])
        row = _pick_aliased_chat(screen, chat_name, alias) if alias else _pick_titled_chat(screen, chat_name, preferences)
        names = [row.name, *([alias.title] if alias else [chat_name])]
        identity = _refuse_shared_title(directory, names) if directory else None
    # The own chat keeps its flag however it was named: --me, an alias or its title
    is_own_chat = (
        chat_name is None or bool(alias and alias.is_self_chat) or row.name == preferences.self_chat_name
        or bool(identity and identity.kind == ROOM_KIND_SELF)
    )
    should_always_confirm = preferences.should_always_confirm_room(row.name) or (
        is_own_chat and preferences.should_always_confirm_self()
    )
    return PickedRoom(row, identity, alias, should_always_confirm)


def _listed_member_count(room: RoomIdentity) -> int | None:
    """What the chat list shows next to the name: nothing for one-to-one chats"""
    return None if room.kind == ROOM_KIND_DIRECT else room.member_count


def _pick_shared_title(
    screen: ChatScreen, room: RoomIdentity, rivals: list[RoomIdentity], preferences: SendPreferences
) -> PickedRoom:
    """Two chats of one title: an open window, or the only listed row with this member count; proven after the open"""
    excluded_chat_ids = load_chat_preferences().excluded_chat_ids
    if any(other.chat_id in excluded_chat_ids for other in [room, *rivals]):
        raise ProKaTalkError(
            "chat_excluded",
            "A chat with this title is on the exclude list, so the two cannot be compared; nothing was sent",
            ["Ask the user to send this in KakaoTalk"],
        )
    proof = SharedTitleProof(_open_chat_database, room.chat_id, [other.chat_id for other in rivals])
    proof.ensure_provable()
    rows = [row for row in screen.search_chat_rows(room.name) if row.name == room.name]
    if not screen.has_open_window(room.name):
        # Opening a chat marks it read: only a row that can be no other chat is opened
        wanted_count = _listed_member_count(room)
        is_count_unique = all(_listed_member_count(other) != wanted_count for other in rivals)
        rows = [row for row in rows if row.member_count == wanted_count] if is_count_unique else []
        if len(rows) != 1:
            rows = []
    if not rows:
        raise ProKaTalkError(
            "chat_id_window_needed",
            "Another chat has this title and the list cannot tell them apart; nothing was sent",
            ["Ask the user to open the wanted chat (only that one) in KakaoTalk, then run again"],
        )
    return PickedRoom(rows[0], room, None, preferences.should_always_confirm_room(room.name), proof)


def pick_room_by_chat_id(screen: ChatScreen, chat_id: int, preferences: SendPreferences) -> PickedRoom:
    """Database id > its title > the same screen checks as a title > the picked room must be that id.
    A title shared with other chats: the opened window has to prove it is this one."""
    directory = load_room_directory()
    room = directory.find_by_id(chat_id) if directory else None
    if room is None:
        raise ProKaTalkError(
            "chat_id_unknown" if directory else "chat_id_unavailable",
            "No chat has this id; nothing was sent" if directory else
            "Sending by chat id needs the local chat database (macOS); nothing was sent",
            ["Take the id from: pro-katalk chats" if directory else "Send with the exact room name instead"],
        )
    rivals = [other for other in directory.find_named(room.name) if other.chat_id != chat_id]
    if rivals and room.kind != ROOM_KIND_SELF:
        return _pick_shared_title(screen, room, rivals, preferences)
    picked = pick_room(screen, None if room.kind == ROOM_KIND_SELF else room.name, preferences, is_title_only=True)
    if picked.identity is None or picked.identity.chat_id != chat_id:
        raise ProKaTalkError(
            "chat_id_not_proven", "The room on screen could not be proven to be this id; nothing was sent",
            ["Ask the user to open that room, then run again"],
        )
    return picked
