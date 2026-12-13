"""Chat aliases, the exclude list and the send settings from config.json, read through this one place."""

import json
from dataclasses import dataclass, field

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_config_folder
from pro_katalk.core.room_name_matching import reduce_to_alias_key

CONFIG_FILE_NAME = "config.json"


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


def _invalid_config() -> ProKaTalkError:
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    return ProKaTalkError("config_invalid", "config.json cannot be read; nothing was done", [f"Fix {config_path}"])


# A broken file must stop the command: silently ignoring it would read excluded chats or skip a setting
def read_config() -> dict:
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    if not config_path.exists():
        return {}
    try:
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise _invalid_config() from error
    if not isinstance(config, dict):
        raise _invalid_config()
    return config


def load_chat_preferences() -> ChatPreferences:
    config = read_config()
    try:
        aliases = {str(alias): int(chat_id) for alias, chat_id in config.get("chat_aliases", {}).items()}
        excluded = frozenset(int(chat_id) for chat_id in config.get("excluded_chat_ids", []))
    except (ValueError, TypeError, AttributeError) as error:
        raise _invalid_config() from error
    return ChatPreferences(aliases, excluded)


def load_send_preferences() -> SendPreferences:
    """Confirmation is off only when config.json says exactly false."""
    send_settings = read_config().get("send", {})
    if not isinstance(send_settings, dict):
        raise _invalid_config()
    requires_confirmation = send_settings.get("requires_confirmation", True)
    self_chat_name = send_settings.get("self_chat_name", "")
    if not isinstance(requires_confirmation, bool) or not isinstance(self_chat_name, str):
        raise _invalid_config()
    return SendPreferences(requires_confirmation, self_chat_name, _parse_room_aliases(send_settings.get("room_aliases", {})))


def _parse_room_aliases(entries) -> dict[str, RoomAlias]:
    """Strict on purpose: a misspelled should_always_confirm would silently send without asking."""
    if not isinstance(entries, dict):
        raise _invalid_config()
    aliases: dict[str, RoomAlias] = {}
    for name, entry in entries.items():
        if not isinstance(entry, dict) or not set(entry) <= ROOM_ALIAS_KEYS:
            raise _invalid_config()
        title, should_always_confirm = entry.get("title"), entry.get("should_always_confirm", False)
        key = reduce_to_alias_key(name)
        if not key or key in aliases or not isinstance(title, str) or not title or not isinstance(should_always_confirm, bool):
            raise _invalid_config()
        aliases[key] = RoomAlias(title, should_always_confirm)
    return aliases
