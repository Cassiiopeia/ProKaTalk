"""The one rule that says whether an action needs the user's yes: every command asks here.

Order: always-confirm room > this room's setting > a send of text by a room's alias > the setting of the action >
the old confirmation switch > ask."""

from dataclasses import dataclass, field, replace

from pro_katalk.core.action_registry import ACTIONS as REGISTERED_ACTIONS
from pro_katalk.core.action_registry import ACTIONS_BY_KEY
from pro_katalk.core.room_name_matching import is_same_room_name
from pro_katalk.core.setting_registry import MODE_ASK, MODE_AUTO
from pro_katalk.platform.chat_screen import ROOM_KIND_DIRECT, ROOM_KIND_SELF
from pro_katalk.services.chat_preferences import SendPreferences, load_send_preferences
from pro_katalk.services.config_file import invalid_config, read_config
from pro_katalk.services.setting_values import read_setting

ACTION_SEND_TEXT = "send-text"
ACTION_SEND_FILE = "send-file"
ACTION_FORWARD = "forward"
ACTION_REACT = "react"
ACTION_EDIT = "edit"
ACTION_DELETE = "delete"
ACTION_REPLY = "reply"
ACTIONS = tuple(action.key for action in REGISTERED_ACTIONS)

# A forward into a room of this many people or more asks, unless that very room was set to auto
WIDE_AUDIENCE_MEMBER_COUNT = 3

MODES = (MODE_ASK, MODE_AUTO)
# What "confirmation off" covered before it was split by action
ACTIONS_OF_OLD_SWITCH = tuple(action.key for action in REGISTERED_ACTIONS if action.is_covered_by_old_switch)
# Keys of confirm.rooms: the chat with yourself, a room by its chat id, or else its exact title
SELF_ROOM_KEY = "(me)"
ROOM_ID_KEY_PREFIX = "id:"


@dataclass(frozen=True)
class ConfirmationPolicy:
    mode_by_action: dict[str, str] = field(default_factory=dict)  # only what was set
    modes_by_room: dict[str, dict[str, str]] = field(default_factory=dict)  # room title or SELF_ROOM_KEY
    preferences: SendPreferences = field(default_factory=SendPreferences)

    def default_mode(self, action: str) -> str:
        """The mode of an action in a room with no setting of its own"""
        if action in self.mode_by_action:
            return self.mode_by_action[action]
        is_switched_off = not self.preferences.requires_confirmation and action in ACTIONS_OF_OLD_SWITCH
        return MODE_AUTO if is_switched_off else ACTIONS_BY_KEY[action].default_confirm

    def room_modes(
        self, action: str, room_title: str, is_self_chat: bool, chat_id: int | None
    ) -> list[str]:
        """Modes saved for this room. "ask" is matched loosely (look-alike titles too); "auto" only by the chat id,
        or by the exact title where no id can be known (Windows): other people can name their rooms"""
        found = []
        for key, modes in self.modes_by_room.items():
            mode = modes.get(action)
            if mode is None:
                continue
            if is_self_chat or key == SELF_ROOM_KEY:
                is_this_room = is_self_chat and key == SELF_ROOM_KEY
            elif key.startswith(ROOM_ID_KEY_PREFIX):
                is_this_room = chat_id is not None and key == f"{ROOM_ID_KEY_PREFIX}{chat_id}"
            elif mode == MODE_ASK:
                is_this_room = is_same_room_name(key, room_title)
            else:
                is_this_room = chat_id is None and key == room_title
            if is_this_room:
                found.append(mode)
        return found

    def is_always_confirm(self, room_title: str, is_self_chat: bool) -> bool:
        return self.preferences.should_always_confirm_room(room_title) or (
            is_self_chat and self.preferences.should_always_confirm_self())

    def is_set_to_auto_by_id(self, action: str, chat_id: int | None) -> bool:
        """The user's yes to this very room, not to a title or to every room"""
        return self.modes_by_room.get(f"{ROOM_ID_KEY_PREFIX}{chat_id}", {}).get(action) == MODE_AUTO

    def allowing(self, chat_id: int | None, is_self_chat: bool, actions: tuple[str, ...]) -> "ConfirmationPolicy":
        """The assistant's time-limited yes: like "auto" set on this room, never over an "ask" the room has"""
        if not actions:
            return self
        key = SELF_ROOM_KEY if is_self_chat else f"{ROOM_ID_KEY_PREFIX}{chat_id}"
        room = dict(self.modes_by_room.get(key, {}))
        room.update({action: MODE_AUTO for action in actions if room.get(action) != MODE_ASK})
        return replace(self, modes_by_room={**self.modes_by_room, key: room})

    def needs_confirmation(
        self, action: str, room_title: str, is_self_chat: bool = False, is_by_alias: bool = False,
        is_title_shared: bool = False, chat_id: int | None = None, member_count: int | None = None,
        room_kind: str | None = None,
    ) -> bool:
        """is_by_alias: the room was named by its alias. is_title_shared: two chats have this title.
        member_count and room_kind None: not known, which is treated as a room many people read"""
        if self.is_always_confirm(room_title, is_self_chat):
            return True
        modes = self.room_modes(action, room_title, is_self_chat, chat_id)
        if MODE_ASK in modes:
            return True
        if ACTIONS_BY_KEY[action].is_auto_only_by_room and MODE_AUTO not in modes:
            return True
        # Easy to aim wrong, or seen by many: only a setting for this chat id stops the question
        is_wide = ACTIONS_BY_KEY[action].is_asked_for_wide_rooms and _may_have_wide_audience(
            room_kind, member_count, is_self_chat)
        if (is_title_shared or is_wide) and not self.is_set_to_auto_by_id(action, chat_id):
            return True
        if MODE_AUTO in modes:
            return False
        if action == ACTION_SEND_TEXT and is_by_alias:
            return False
        return self.default_mode(action) == MODE_ASK


def _may_have_wide_audience(room_kind: str | None, member_count: int | None, is_self_chat: bool) -> bool:
    if is_self_chat or room_kind in (ROOM_KIND_DIRECT, ROOM_KIND_SELF):
        return False
    # A group or open chat whose count is missing (stored as 0) can be any size
    return not member_count or member_count >= WIDE_AUDIENCE_MEMBER_COUNT


def _parse_modes(entry) -> dict[str, str]:
    """Strict: a misspelled action or mode would silently stop asking or keep asking"""
    if not isinstance(entry, dict) or not all(key in ACTIONS and value in MODES for key, value in entry.items()):
        raise invalid_config()
    return dict(entry)


def load_confirmation_policy() -> ConfirmationPolicy:
    preferences = load_send_preferences()
    stored = read_config().get("confirm", {})
    if not isinstance(stored, dict):
        raise invalid_config()
    mode_by_action = _parse_modes({key: value for key, value in stored.items() if key != "rooms"})
    modes_by_room = {key: _parse_modes(entry) for key, entry in read_setting("confirm.rooms").items()}
    if not all(key[len(ROOM_ID_KEY_PREFIX):].isdecimal()
               for key in modes_by_room if key.startswith(ROOM_ID_KEY_PREFIX)):
        raise invalid_config()
    return ConfirmationPolicy(mode_by_action, modes_by_room, preferences)
