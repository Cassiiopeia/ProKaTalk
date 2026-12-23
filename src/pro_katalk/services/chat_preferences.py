"""Chat aliases, the exclude list and the send settings from config.json, read through this one place."""

from dataclasses import dataclass, field

from pro_katalk.core.room_name_matching import is_same_room_name, reduce_to_alias_key
from pro_katalk.services.config_file import invalid_config, read_config


@dataclass(frozen=True)
class ChatPreferences:
    chat_id_by_alias: dict[str, int] = field(default_factory=dict)
    excluded_chat_ids: frozenset[int] = frozenset()
    # Windows has no chat ids: exact titles of rooms that are never read or exported
    excluded_room_titles: tuple[str, ...] = ()

    def is_room_excluded(self, title: str) -> bool:
        return any(is_same_room_name(excluded, title) for excluded in self.excluded_room_titles)


# KakaoTalk help for PC: "개당 최대 300MB" per file (https://cs.kakao.com/helps_html/1073209399?locale=ko)
DEFAULT_MAXIMUM_FILE_MEGABYTES = 300
ROOM_ALIAS_KEYS = {"title", "is_self_chat", "should_always_confirm"}


@dataclass(frozen=True)
class RoomAlias:
    title: str  # the room's exact title, emoji and styled letters included; "" for the self chat
    should_always_confirm: bool = False
    is_self_chat: bool = False  # found by the self chat badge, so a shared title does not matter


@dataclass(frozen=True)
class SendPreferences:
    requires_confirmation: bool = True
    self_chat_name: str = ""
    maximum_file_megabytes: int = DEFAULT_MAXIMUM_FILE_MEGABYTES
    should_try_windows_file_sending: bool = True
    room_aliases: dict[str, RoomAlias] = field(default_factory=dict)  # keyed by reduce_to_alias_key

    def find_room_alias(self, name: str) -> RoomAlias | None:
        return self.room_aliases.get(reduce_to_alias_key(name))

    def should_always_confirm_room(self, title: str) -> bool:
        """A second name for a room must not get around the first one's always-confirm"""
        return any(alias.should_always_confirm and is_same_room_name(alias.title, title) for alias in self.room_aliases.values())

    def should_always_confirm_self(self) -> bool:
        return any(alias.should_always_confirm and alias.is_self_chat for alias in self.room_aliases.values())


def load_chat_preferences() -> ChatPreferences:
    config = read_config()
    alias_entries = config.get("chat_aliases", {})
    excluded_entries = config.get("excluded_chat_ids", [])
    # A string here would be read letter by letter, leaving the excluded chat readable
    title_entries = config.get("excluded_room_titles", [])
    if not isinstance(alias_entries, dict) or not isinstance(excluded_entries, list):
        raise invalid_config()
    if not isinstance(title_entries, list) or not all(isinstance(title, str) and title for title in title_entries):
        raise invalid_config()
    aliases = {str(alias): _parse_chat_id(chat_id) for alias, chat_id in alias_entries.items()}
    excluded_chat_ids = frozenset(_parse_chat_id(chat_id) for chat_id in excluded_entries)
    return ChatPreferences(aliases, excluded_chat_ids, tuple(title_entries))


def is_chat_id_text(text: str) -> bool:
    """Whole-number text only: no sign, spaces, underscores or look-alike digits such as '²'"""
    return text.isdecimal()


def _parse_chat_id(value) -> int:
    """A whole number, also written as text; anything int() would round or reinterpret is refused."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and is_chat_id_text(value):
        return int(value)
    raise invalid_config()


def load_send_preferences() -> SendPreferences:
    """Confirmation is off only when config.json says exactly false."""
    send_settings = read_config().get("send", {})
    if not isinstance(send_settings, dict):
        raise invalid_config()
    requires_confirmation = send_settings.get("requires_confirmation", True)
    self_chat_name = send_settings.get("self_chat_name", "")
    maximum_file_megabytes = send_settings.get("maximum_file_megabytes", DEFAULT_MAXIMUM_FILE_MEGABYTES)
    is_megabytes_valid = isinstance(maximum_file_megabytes, int) and not isinstance(maximum_file_megabytes, bool)
    should_try_windows_file_sending = send_settings.get("should_try_windows_file_sending", True)
    if (
        not isinstance(requires_confirmation, bool)
        or not isinstance(self_chat_name, str)
        or not is_megabytes_valid
        or not isinstance(should_try_windows_file_sending, bool)
    ):
        raise invalid_config()
    return SendPreferences(
        requires_confirmation,
        self_chat_name,
        maximum_file_megabytes,
        should_try_windows_file_sending,
        _parse_room_aliases(send_settings.get("room_aliases", {})),
    )


def _parse_room_aliases(entries) -> dict[str, RoomAlias]:
    """Strict on purpose: a misspelled should_always_confirm would silently send without asking."""
    if not isinstance(entries, dict):
        raise invalid_config()
    aliases: dict[str, RoomAlias] = {}
    for name, entry in entries.items():
        if not isinstance(entry, dict) or not set(entry) <= ROOM_ALIAS_KEYS:
            raise invalid_config()
        title, should_always_confirm = entry.get("title", ""), entry.get("should_always_confirm", False)
        is_self_chat = entry.get("is_self_chat", False)
        key = reduce_to_alias_key(name)
        is_valid_target = isinstance(title, str) and isinstance(is_self_chat, bool) and bool(title) != is_self_chat
        if not key or key in aliases or not is_valid_target or not isinstance(should_always_confirm, bool):
            raise invalid_config()
        aliases[key] = RoomAlias(title, should_always_confirm, is_self_chat)
    return aliases
