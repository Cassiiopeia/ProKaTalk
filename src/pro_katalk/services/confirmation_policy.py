"""The one rule that says whether an action needs the user's yes: every command asks here.

Order: always-confirm room > this room's setting > a send of text by a room's alias > the setting of the action >
the old confirmation switch > ask."""

from dataclasses import dataclass, field

from pro_katalk.core.room_name_matching import is_same_room_name
from pro_katalk.services.chat_preferences import SendPreferences, load_send_preferences
from pro_katalk.services.config_file import invalid_config, read_config

ACTION_SEND_TEXT = "send-text"
ACTION_SEND_FILE = "send-file"
ACTION_FORWARD = "forward"
ACTION_REACT = "react"
ACTIONS = (ACTION_SEND_TEXT, ACTION_SEND_FILE, ACTION_FORWARD, ACTION_REACT)

MODE_ASK = "ask"
MODE_AUTO = "auto"
MODES = (MODE_ASK, MODE_AUTO)
# What "confirmation off" covered before it was split by action; forwarding never followed it
ACTIONS_OF_OLD_SWITCH = (ACTION_SEND_TEXT, ACTION_SEND_FILE, ACTION_REACT)
# config.json key of the chat with yourself, which has no title of its own
SELF_ROOM_KEY = "(me)"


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
        return MODE_AUTO if is_switched_off else MODE_ASK

    def room_modes(self, room_title: str, is_self_chat: bool) -> list[dict[str, str]]:
        """Settings saved for this room (more than one when titles differ only in spacing)"""
        return [
            modes for title, modes in self.modes_by_room.items()
            if (title == SELF_ROOM_KEY if is_self_chat else is_same_room_name(title, room_title))
        ]

    def is_always_confirm(self, room_title: str, is_self_chat: bool) -> bool:
        return self.preferences.should_always_confirm_room(room_title) or (
            is_self_chat and self.preferences.should_always_confirm_self())

    def needs_confirmation(
        self, action: str, room_title: str, is_self_chat: bool = False, is_by_alias: bool = False,
        is_title_shared: bool = False,
    ) -> bool:
        """is_by_alias: the room was named by its alias. is_title_shared: two chats have this title"""
        if self.is_always_confirm(room_title, is_self_chat):
            return True
        modes = [modes[action] for modes in self.room_modes(room_title, is_self_chat) if action in modes]
        if MODE_ASK in modes:
            return True
        # A setting saved under a title must not reach the other chat of that title
        if MODE_AUTO in modes and not is_title_shared:
            return False
        if action == ACTION_SEND_TEXT and is_by_alias:
            return False
        return self.default_mode(action) == MODE_ASK


def _parse_modes(entry) -> dict[str, str]:
    """Strict: a misspelled action or mode would silently stop asking or keep asking"""
    if not isinstance(entry, dict) or not all(key in ACTIONS and value in MODES for key, value in entry.items()):
        raise invalid_config()
    return dict(entry)


def load_confirmation_policy() -> ConfirmationPolicy:
    preferences = load_send_preferences()
    stored = read_config().get("confirm", {})
    if not isinstance(stored, dict) or not isinstance(stored.get("rooms", {}), dict):
        raise invalid_config()
    mode_by_action = _parse_modes({key: value for key, value in stored.items() if key != "rooms"})
    modes_by_room = {title: _parse_modes(entry) for title, entry in stored.get("rooms", {}).items()}
    return ConfirmationPolicy(mode_by_action, modes_by_room, preferences)
