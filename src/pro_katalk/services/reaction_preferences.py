"""The reaction settings in config.json and what was learned from the picker (work/react)."""

import json
from dataclasses import dataclass

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.core.reaction_catalog import DEFAULT_REACTION, ReactionEntry, build_keys, find_matches
from pro_katalk.services.config_file import invalid_config, read_config

WORK_FEATURE = "react"
CATALOG_FILE_NAME = "catalog.json"
LEARNED_IDS_FILE_NAME = "learned_ids.json"


@dataclass(frozen=True)
class ReactionPreferences:
    default_reaction: str = DEFAULT_REACTION
    auto_chat_ids: frozenset[int] = frozenset()  # off for every room not listed


def load_reaction_preferences() -> ReactionPreferences:
    settings = read_config().get("react", {})
    if not isinstance(settings, dict):
        raise invalid_config()
    default_reaction = settings.get("default_reaction", DEFAULT_REACTION)
    chat_ids = settings.get("auto_chat_ids", [])
    # type() rather than isinstance: true must not pass as a chat id
    if not isinstance(default_reaction, str) or not default_reaction.strip():
        raise invalid_config()
    if not isinstance(chat_ids, list) or not all(type(chat_id) is int for chat_id in chat_ids):
        raise invalid_config()
    return ReactionPreferences(default_reaction, frozenset(chat_ids))


def _read_work_file(name: str, empty):
    try:
        return json.loads((resolve_work_folder(WORK_FEATURE) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty


def _write_work_file(name: str, value) -> None:
    folder = resolve_work_folder(WORK_FEATURE)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def load_cached_catalog() -> list[ReactionEntry]:
    """The list read from the picker last time; empty before the first read"""
    return [(str(set_name), str(description)) for set_name, description in _read_work_file(CATALOG_FILE_NAME, [])]


def save_catalog(entries: list[ReactionEntry]) -> None:
    _write_work_file(CATALOG_FILE_NAME, entries)


def check_reaction_setting(query: str) -> str:
    """The key to store. Checked against the saved list when there is one, else when it is first used"""
    cleaned = query.strip()
    if not cleaned:
        raise ProKaTalkError("setting_invalid", "A reaction cannot be empty", ["pro-katalk react --list"])
    entries = load_cached_catalog()
    if not entries:
        return cleaned
    matches, keys = find_matches(entries, cleaned), build_keys(entries)
    if len(matches) != 1:
        raise ProKaTalkError(
            "reaction_name_ambiguous" if matches else "reaction_not_available",
            "Not exactly one usable reaction has this name; nothing was changed",
            ["pro-katalk react --list"],
            data={"candidates": [keys[index] for index in matches]},
        )
    return keys[matches[0]]


def load_learned_id(key: str) -> tuple | None:
    """The id a key turned out to have when this tool pressed it"""
    found = _read_work_file(LEARNED_IDS_FILE_NAME, {}).get(key)
    return tuple(found) if found else None


def save_learned_id(key: str, reaction_id: tuple) -> None:
    learned = _read_work_file(LEARNED_IDS_FILE_NAME, {})
    _write_work_file(LEARNED_IDS_FILE_NAME, {**learned, key: list(reaction_id)})
