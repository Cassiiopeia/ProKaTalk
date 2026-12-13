"""Chat aliases, the exclude list and the send settings from config.json, read through this one place."""

from dataclasses import dataclass, field

from pro_katalk.core.room_name_matching import reduce_to_alias_key
from pro_katalk.services.config_file import invalid_config, read_config


@dataclass(frozen=True)
class ChatPreferences:
    chat_id_by_alias: dict[str, int] = field(default_factory=dict)
    excluded_chat_ids: frozenset[int] = frozenset()


ROOM_ALIAS_KEYS = {"title", "should_always_confirm"}


@dataclass(frozen=True)
class RoomAlias:
    title: str  # the room's exact title, emoji and styled letters included
    should_always_confirm: bool = False


@dataclass(frozen=True)
class SendPreferences:
    requires_confirmation: bool = True
    self_chat_name: str = ""
    room_aliases: dict[str, RoomAlias] = field(default_factory=dict)  # keyed by reduce_to_alias_key

    def find_room_alias(self, name: str) -> RoomAlias | None:
        return self.room_aliases.get(reduce_to_alias_key(name))


def load_chat_preferences() -> ChatPreferences:
    config = read_config()
    try:
        aliases = {str(alias): int(chat_id) for alias, chat_id in config.get("chat_aliases", {}).items()}
        excluded = frozenset(int(chat_id) for chat_id in config.get("excluded_chat_ids", []))
    except (ValueError, TypeError, AttributeError) as error:
        raise invalid_config() from error
    return ChatPreferences(aliases, excluded)


def load_send_preferences() -> SendPreferences:
    """Confirmation is off only when config.json says exactly false."""
    send_settings = read_config().get("send", {})
    if not isinstance(send_settings, dict):
        raise invalid_config()
    requires_confirmation = send_settings.get("requires_confirmation", True)
    self_chat_name = send_settings.get("self_chat_name", "")
    if not isinstance(requires_confirmation, bool) or not isinstance(self_chat_name, str):
        raise invalid_config()
    return SendPreferences(requires_confirmation, self_chat_name, _parse_room_aliases(send_settings.get("room_aliases", {})))


def _parse_room_aliases(entries) -> dict[str, RoomAlias]:
    """Strict on purpose: a misspelled should_always_confirm would silently send without asking."""
    if not isinstance(entries, dict):
        raise invalid_config()
    aliases: dict[str, RoomAlias] = {}
    for name, entry in entries.items():
        if not isinstance(entry, dict) or not set(entry) <= ROOM_ALIAS_KEYS:
            raise invalid_config()
        title, should_always_confirm = entry.get("title"), entry.get("should_always_confirm", False)
        key = reduce_to_alias_key(name)
        if not key or key in aliases or not isinstance(title, str) or not title or not isinstance(should_always_confirm, bool):
            raise invalid_config()
        aliases[key] = RoomAlias(title, should_always_confirm)
    return aliases
