"""Chat aliases and the exclude list from config.json, read through this one place."""

import json
from dataclasses import dataclass, field

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_config_folder

CONFIG_FILE_NAME = "config.json"


@dataclass(frozen=True)
class ChatPreferences:
    chat_id_by_alias: dict[str, int] = field(default_factory=dict)
    excluded_chat_ids: frozenset[int] = frozenset()


def load_chat_preferences() -> ChatPreferences:
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    if not config_path.exists():
        return ChatPreferences()
    # A broken file must stop the command: silently ignoring it would read excluded chats
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        aliases = {str(alias): int(chat_id) for alias, chat_id in config.get("chat_aliases", {}).items()}
        excluded = frozenset(int(chat_id) for chat_id in config.get("excluded_chat_ids", []))
    except (ValueError, TypeError, AttributeError) as error:
        raise ProKaTalkError(
            "config_invalid", "config.json cannot be read; nothing was done", [f"Fix {config_path}"]
        ) from error
    return ChatPreferences(aliases, excluded)
