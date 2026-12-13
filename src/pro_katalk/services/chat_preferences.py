"""Chat aliases, the exclude list and the send settings from config.json, read through this one place."""

import json
from dataclasses import dataclass, field

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_config_folder

CONFIG_FILE_NAME = "config.json"


@dataclass(frozen=True)
class ChatPreferences:
    chat_id_by_alias: dict[str, int] = field(default_factory=dict)
    excluded_chat_ids: frozenset[int] = frozenset()


@dataclass(frozen=True)
class SendPreferences:
    requires_confirmation: bool = True
    self_chat_name: str = ""


def _invalid_config() -> ProKaTalkError:
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    return ProKaTalkError("config_invalid", "config.json cannot be read; nothing was done", [f"Fix {config_path}"])


# A broken file must stop the command: silently ignoring it would read excluded chats or skip a setting
def _read_config() -> dict:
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
    config = _read_config()
    try:
        aliases = {str(alias): int(chat_id) for alias, chat_id in config.get("chat_aliases", {}).items()}
        excluded = frozenset(int(chat_id) for chat_id in config.get("excluded_chat_ids", []))
    except (ValueError, TypeError, AttributeError) as error:
        raise _invalid_config() from error
    return ChatPreferences(aliases, excluded)


def load_send_preferences() -> SendPreferences:
    """Confirmation is off only when config.json says exactly false."""
    send_settings = _read_config().get("send", {})
    if not isinstance(send_settings, dict):
        raise _invalid_config()
    requires_confirmation = send_settings.get("requires_confirmation", True)
    self_chat_name = send_settings.get("self_chat_name", "")
    if not isinstance(requires_confirmation, bool) or not isinstance(self_chat_name, str):
        raise _invalid_config()
    return SendPreferences(requires_confirmation, self_chat_name)
