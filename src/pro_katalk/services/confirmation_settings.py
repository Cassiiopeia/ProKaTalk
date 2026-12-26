"""config confirm: show what asks and what does not, and change it. Asking less takes the user's yes."""

from dataclasses import dataclass

from pro_katalk.core.action_registry import ACTIONS_BY_KEY
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import is_same_room_name
from pro_katalk.platform.chat_screen import ROOM_KIND_SELF
from pro_katalk.services.chat_preferences import load_chat_preferences
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.confirmation_policy import (
    ACTION_SEND_TEXT,
    ACTIONS,
    ACTIONS_OF_OLD_SWITCH,
    MODE_ASK,
    MODE_AUTO,
    MODES,
    ROOM_ID_KEY_PREFIX,
    SELF_ROOM_KEY,
    ConfirmationPolicy,
    load_confirmation_policy,
)
from pro_katalk.services.room_identity import RoomDirectory, find_nickname_room, load_room_directory
from pro_katalk.services.safety_loosening import check_loosening

# Removes a setting, so the order below it applies again
MODE_DEFAULT = "default"
# What --room takes for the chat with yourself
SELF_ROOM_WORD = "me"


def show_confirmations() -> CommandResult:
    policy = load_confirmation_policy()
    directory = load_room_directory()
    asks = [action for action in ACTIONS if policy.default_mode(action) == MODE_ASK]
    unasked = [action for action in ACTIONS if action not in asks]
    named = sorted(policy.preferences.room_aliases)
    always = sorted(name for name, alias in policy.preferences.room_aliases.items() if alias.should_always_confirm)
    table = "\n".join((
        "| Asks first | " + (", ".join(asks) or "nothing") + " |",
        "|---|---|",
        "| Does not ask | " + (", ".join(unasked) or "nothing") + " |",
    ))
    return CommandResult(
        is_ok=True, code="confirmations_shown", summary="What needs the user's yes",
        data={
            "asks": asks,
            "does_not_ask": unasked,
            "table_markdown": table,
            "rooms": [{"room": _room_label(key, directory), **modes} for key, modes in policy.modes_by_room.items()],
            # A text sent by one of these names goes out unasked, unless the room is always-confirm
            "names_that_send_text_unasked": [name for name in named if name not in always],
            "always_confirm_names": always,
        },
    )


@dataclass(frozen=True)
class RoomChoice:
    """The room a --room word means"""

    title: str  # "" for the chat with yourself
    chat_id: int | None  # None when no id can be known (no database) or no room has the title
    is_self_chat: bool
    kind: str | None = None
    member_count: int | None = None  # None when not known

    def to_shown_dict(self) -> dict:
        """The room the user says yes to; the token is tied to it, not to the word they typed"""
        return {"title": "the chat with yourself" if self.is_self_chat else self.title, "chat_id": self.chat_id,
                "kind": self.kind, "member_count": self.member_count}

    def key(self, mode: str) -> str:
        """"auto" is kept by id so it cannot reach another room; "ask" by title, so look-alikes ask too"""
        if self.is_self_chat:
            return SELF_ROOM_KEY
        return f"{ROOM_ID_KEY_PREFIX}{self.chat_id}" if mode == MODE_AUTO and self.chat_id is not None else self.title

    def all_keys(self) -> set[str]:
        return {self.key(MODE_ASK), self.key(MODE_AUTO)}


def _find_room(policy: ConfirmationPolicy, room: str, mode: str) -> RoomChoice:
    """me, an alias, a nickname, a chat id or an exact title; the own name is the own chat. Saving needs the room"""
    alias = policy.preferences.find_room_alias(room)
    if room == SELF_ROOM_WORD or (alias and alias.is_self_chat):
        own = load_room_directory()
        found = own.find_self() if own else None
        return RoomChoice("", found.chat_id if found else None, True)
    directory = load_room_directory()
    title = alias.title if alias else room
    if directory is None:
        # A nickname stands for a chat id: without the database the setting would be saved under a word no room has
        if not alias and room in load_chat_preferences().chat_id_by_alias:
            raise ProKaTalkError(
                "chat_not_found", "The room of this nickname cannot be looked up; nothing was changed",
                ["Give the room's exact title"])
        return RoomChoice(title, None, False)
    by_id = directory.find_by_id(int(room)) if room.isdecimal() and not alias else None
    by_id = by_id or (None if alias else find_nickname_room(room, directory))
    matches = [by_id] if by_id else [found for found in directory.find_named(title) if found.name == title]
    if len(matches) > 1:
        raise ProKaTalkError(
            "chat_name_ambiguous", f"{len(matches)} chats have this title; nothing was changed",
            ["Ask the user which one (kind, member count, last message), then use its chat id as --room"],
            data={"candidates": [{"chat_id": found.chat_id, **found.to_shown_dict()} for found in matches]},
        )
    if not matches:
        # A setting no room has would be answered as saved and never apply; "auto" would even wait for whoever
        # names a room like it. Removing (default) stays possible for a room that is gone
        if mode != MODE_DEFAULT:
            raise ProKaTalkError(
                "chat_not_found", "No chat has exactly this title; nothing was changed",
                ["Take the title or the chat id from: pro-katalk chats"],
                data={"candidates": [{"chat_id": found.chat_id, "title": found.name}
                                     for found in directory.find_named(title)]},
            )
        return RoomChoice(title, None, False)
    found = matches[0]
    is_self_chat = found.kind == ROOM_KIND_SELF
    return RoomChoice("" if is_self_chat else found.name, found.chat_id, is_self_chat, found.kind, found.member_count or None)


def _room_label(key: str, directory: RoomDirectory | None) -> str:
    if key == SELF_ROOM_KEY:
        return "the chat with yourself"
    if not key.startswith(ROOM_ID_KEY_PREFIX):
        return key
    room = directory.find_by_id(int(key[len(ROOM_ID_KEY_PREFIX):])) if directory else None
    return f"{room.name} ({key})" if room else key


def _keys_of_title(title: str, is_self_chat: bool, directory: RoomDirectory | None) -> set[str]:
    """Every key a room of this title can be saved under"""
    if is_self_chat:
        return {SELF_ROOM_KEY}
    rooms = directory.find_named(title) if directory else []
    return {title, *(f"{ROOM_ID_KEY_PREFIX}{room.chat_id}" for room in rooms)}


def actions_left_on_auto(title: str, is_self_chat: bool) -> list[str]:
    """What stops asking for this room once its always-confirm name is gone: its own settings and the general ones"""
    policy = load_confirmation_policy()
    keys = _keys_of_title(title, is_self_chat, load_room_directory())
    return [action for action in ACTIONS
            if policy.default_mode(action) == MODE_AUTO
            or any(policy.modes_by_room.get(key, {}).get(action) == MODE_AUTO for key in keys)]


def _names_sending_unasked(policy: ConfirmationPolicy) -> list[str]:
    return sorted(name for name, alias in policy.preferences.room_aliases.items() if not alias.should_always_confirm)


def _say_names_still_unasked(policy: ConfirmationPolicy) -> list[str]:
    names = _names_sending_unasked(policy)
    if not names:
        return []
    return [f"A text sent by these room names still goes out unasked: {', '.join(names)}; set a room to ask to change it"]


def _rooms_on_auto(modes_by_room: dict, actions: list[str]) -> list[str]:
    return [key for key, modes in modes_by_room.items() if any(modes.get(action) == MODE_AUTO for action in actions)]


def _take_auto_from_rooms(confirm: dict, actions: list[str]) -> None:
    for key in _rooms_on_auto(confirm.get("rooms", {}), actions):
        for action in actions:
            if confirm["rooms"][key].get(action) == MODE_AUTO:
                del confirm["rooms"][key][action]
        if not confirm["rooms"][key]:
            del confirm["rooms"][key]


def _say_rooms_remaining(confirm: dict, actions: list[str], command: str) -> tuple[list[str], list[str]]:
    """(rooms that still do not ask, what to tell the user about them)"""
    remaining = _rooms_on_auto(confirm.get("rooms", {}), actions)
    if not remaining:
        return [], []
    directory = load_room_directory()
    labels = [_room_label(key, directory) for key in remaining]
    return labels, [
        f"These rooms still do not ask: {', '.join(labels)}",
        f"Ask the user once whether they ask again too; if yes run: {command} --with-rooms",
    ]


def set_confirmation(
    action: str, mode: str, room: str | None, confirm_token: str | None, is_with_rooms: bool = False
) -> CommandResult:
    if action not in ACTIONS or mode not in (*MODES, MODE_DEFAULT) or (room is not None and not room.strip()):
        raise ProKaTalkError(
            "setting_invalid", "Wrong values for this setting",
            [f"pro-katalk config confirm set <{'|'.join(ACTIONS)}> <ask|auto|default> [--room <room>]"],
        )
    if room is None and mode == MODE_AUTO and ACTIONS_BY_KEY[action].is_auto_only_by_room:
        raise ProKaTalkError(
            "setting_invalid", f"{action} can only be set to auto for one room, never for every room",
            [f"pro-katalk config confirm set {action} auto --room <room>"],
        )
    before = load_confirmation_policy()
    choice = None if room is None else _find_room(before, room, mode)
    config = read_config()
    confirm = config.setdefault("confirm", {})
    if choice is None:
        if mode == MODE_DEFAULT:
            confirm.pop(action, None)
        else:
            confirm[action] = mode
        if is_with_rooms and mode == MODE_ASK:
            _take_auto_from_rooms(confirm, [action])
    else:
        rooms = confirm.setdefault("rooms", {})
        # One room, one setting per action: whatever was saved under its other key goes
        for key in choice.all_keys():
            rooms.get(key, {}).pop(action, None)
        if mode != MODE_DEFAULT:
            rooms.setdefault(choice.key(mode), {})[action] = mode
        for key in [key for key, modes in rooms.items() if not modes]:
            del rooms[key]
    after = _policy_of(config, before)
    change = {"setting": "confirm", "action": action,
              "room": "every room" if choice is None else choice.to_shown_dict(), "to": mode}
    # A room's "auto" outlives the other settings, so writing one is always the user's decision
    if (choice is not None and mode == MODE_AUTO) or _is_loosened(before, after, action, choice):
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    write_config(config)
    remaining, hints = [], []
    # "default" can end in asking again too
    if choice is None and after.default_mode(action) == MODE_ASK:
        remaining, hints = _say_rooms_remaining(confirm, [action], f"pro-katalk config confirm set {action} ask")
    if choice is not None and mode == MODE_AUTO and before.is_always_confirm(choice.title, choice.is_self_chat):
        hints.append("This room is always-confirm, which wins: it still asks")
    if action == ACTION_SEND_TEXT and choice is None and after.default_mode(action) == MODE_ASK:
        hints += _say_names_still_unasked(before)
    return CommandResult(
        is_ok=True, code="setting_saved", summary=f"{action}: {mode} ({room or 'every room'})",
        data={"action": action, "mode": mode, "room": room, "rooms_still_auto": remaining}, hints=hints,
    )


def _policy_of(config: dict, before: ConfirmationPolicy) -> ConfirmationPolicy:
    """The policy a config about to be written would give"""
    confirm = config["confirm"]
    return ConfirmationPolicy(
        {name: value for name, value in confirm.items() if name != "rooms"}, confirm.get("rooms", {}),
        before.preferences,
    )


def _asked_ways(policy: ConfirmationPolicy, action: str, choice: RoomChoice | None) -> list[bool]:
    """Whether it asks, for each way the room can be named: by its title and, when it has one, by its alias"""
    if choice is None:
        return [policy.default_mode(action) == MODE_ASK]
    has_alias = any(
        alias.is_self_chat if choice.is_self_chat else is_same_room_name(alias.title, choice.title)
        for alias in policy.preferences.room_aliases.values()
    )
    return [policy.needs_confirmation(
                action, choice.title, choice.is_self_chat, is_by_alias, chat_id=choice.chat_id,
                member_count=choice.member_count, room_kind=choice.kind)
            for is_by_alias in ((False, True) if has_alias else (False,))]


def _is_loosened(
    before: ConfirmationPolicy, after: ConfirmationPolicy, action: str, choice: RoomChoice | None
) -> bool:
    ways = zip(_asked_ways(before, action, choice), _asked_ways(after, action, choice), strict=True)
    return any(did_ask and not does_ask for did_ask, does_ask in ways)


def set_every_confirmation(
    is_required: bool, confirm_token: str | None, is_with_rooms: bool = False
) -> CommandResult:
    """The old on/off switch: off covers what it always covered, on also asks before forwarding"""
    before = load_confirmation_policy()
    wanted = {action: MODE_ASK for action in ACTIONS} if is_required else {
        action: MODE_AUTO for action in ACTIONS_OF_OLD_SWITCH}
    loosened = [action for action, mode in wanted.items()
                if mode == MODE_AUTO and before.default_mode(action) == MODE_ASK]
    if loosened:
        change = {"setting": "confirm", "actions": loosened, "from": MODE_ASK, "to": MODE_AUTO}
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    config = read_config()
    confirm = config.setdefault("confirm", {})
    confirm.update(wanted)
    remaining, hints = [], []
    if is_required:
        if is_with_rooms:
            _take_auto_from_rooms(confirm, list(ACTIONS))
        remaining, hints = _say_rooms_remaining(confirm, list(ACTIONS), "pro-katalk config confirmation on")
        hints += _say_names_still_unasked(before)
    # The old key is folded into the settings by action, so there is one place to read
    config.setdefault("send", {}).pop("requires_confirmation", None)
    write_config(config)
    return CommandResult(
        is_ok=True, code="setting_saved", summary=f"Confirmation is {'on' if is_required else 'off'}",
        data={"requires_confirmation": is_required, "confirm": wanted, "rooms_still_auto": remaining}, hints=hints,
    )
