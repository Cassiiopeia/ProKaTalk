"""The user's settings, changed by command: show and change config.json without touching other settings."""

import copy

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.core.room_name_matching import does_room_name_contain, is_same_room_name
from pro_katalk.core.setting_registry import KIND_BOOL, KIND_INTEGER, SETTINGS, Setting
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import is_chat_id_text, load_chat_preferences, load_send_preferences
from pro_katalk.services.chat_reading import list_excluded_rooms, resolve_chat_id
from pro_katalk.services.config_file import back_up_config, read_config, write_config
from pro_katalk.services.confirmation_policy import (
    ACTION_SEND_FILE,
    ACTION_SEND_TEXT,
    ACTIONS,
    load_confirmation_policy,
)
from pro_katalk.services.login import has_saved_login
from pro_katalk.services.reaction_preferences import check_reaction_setting
from pro_katalk.services.safety_loosening import check_loosening
from pro_katalk.services.setting_values import read_setting
from pro_katalk.services.speaking_styles import load_speaking_styles


def _read_valid_config() -> dict:
    """A broken file stops here instead of being rewritten."""
    load_send_preferences()
    load_chat_preferences()
    load_speaking_styles()
    return read_config()


def _saved(summary: str, data: dict) -> CommandResult:
    return CommandResult(is_ok=True, code="setting_saved", summary=summary, data=data)


def _parse_chat_id(text: str) -> int:
    if not is_chat_id_text(text):
        raise ProKaTalkError("setting_invalid", "A chat id is a whole number", ["pro-katalk chats"])
    return int(text)


# Shown settings whose stored form is parsed before it is shown
def _shown_values() -> dict:
    chat_preferences = load_chat_preferences()
    return {
        "send.room_aliases": read_setting("send.room_aliases"),
        "chat_aliases": chat_preferences.chat_id_by_alias,
        "excluded_chat_ids": sorted(chat_preferences.excluded_chat_ids),
        "excluded_room_titles": list(chat_preferences.excluded_room_titles),
        "speaking_styles": read_config().get("speaking_styles", {}),
    }


def show_settings() -> CommandResult:
    load_send_preferences()
    parsed = _shown_values()
    data = {"confirm": {action: load_confirmation_policy().default_mode(action) for action in ACTIONS}}
    for setting in sorted((s for s in SETTINGS if s.shown_position), key=lambda s: s.shown_position):
        data[setting.name] = parsed[setting.key] if setting.key in parsed else read_setting(setting.key)
    data.update(_named_exclusions())
    return CommandResult(
        is_ok=True, code="settings_shown", summary="The current settings", data=data, hints=_say_ineffective_old_values())


def _say_ineffective_old_values() -> list[str]:
    """An old true that now could act is not taken as a yes: the user is asked to turn it on again"""
    return [
        f"{setting.replaces_key} was true but never did anything. It works now only after: pro-katalk {setting.command}"
        for setting in SETTINGS
        if setting.replaces_key and read_setting(setting.replaces_key) and not read_setting(setting.key)
    ]


def set_simple_setting(setting: Setting, text: str, confirm_token: str | None = None) -> CommandResult:
    """An on/off or whole-number setting: checked by its kind; a loosening change takes the user's yes"""
    if setting.kind == KIND_INTEGER and (not text.isdecimal() or int(text) < 1):
        raise ProKaTalkError("setting_invalid", "The limit is a whole number of megabytes, 1 or more", ["pro-katalk config show"])
    value = text == "on" if setting.kind == KIND_BOOL else int(text)
    config = _read_valid_config()
    before = read_setting(setting.key)
    if setting.loosens(before, value):
        change = {"setting": setting.key, "from": before, "to": value}
        if value and setting.turn_on_warning:
            change.update(warning=setting.turn_on_warning, warning_korean=setting.turn_on_warning_korean)
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    *parents, name = setting.key.split(".")
    block = config
    for parent in parents:
        block = block.setdefault(parent, {})
    block[name] = value
    if setting.replaces_key:
        block.pop(setting.replaces_key.rsplit(".", 1)[-1], None)
    write_config(config)
    saved = _saved(setting.saved_texts[0 if value is not False else 1], {setting.name: value})
    if setting.is_saved_login_needed and value and not has_saved_login():
        saved.hints.append("No login is saved, so nothing happens yet: ask the user to run in a terminal: pro-katalk auth set")
    return saved


def set_self_chat_name(title: str, confirm_token: str | None) -> CommandResult:
    config = _read_valid_config()
    preferences = load_send_preferences()
    # Windows finds the own chat by this title, so a new one moves every send that does not ask
    policy = load_confirmation_policy()
    is_sent_unasked = not preferences.should_always_confirm_self() and (
        any(not policy.needs_confirmation(action, title, is_self_chat=True)
            for action in (ACTION_SEND_TEXT, ACTION_SEND_FILE))
        or any(alias.is_self_chat for alias in preferences.room_aliases.values())
    )
    if current_platform_name() == PLATFORM_WINDOWS and is_sent_unasked and title != preferences.self_chat_name:
        change = {"setting": "send.self_chat_name", "from": preferences.self_chat_name, "to": title}
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    config.setdefault("send", {})["self_chat_name"] = title
    write_config(config)
    return _saved("The title of the user's own chat was saved", {"self_chat_name": title})


def exclude_chat(chat_text: str) -> CommandResult:
    """A chat id on macOS; a room title on Windows, which has no ids"""
    if current_platform_name() == PLATFORM_WINDOWS:
        return _exclude_room_title(chat_text)
    config = _read_valid_config()
    chat_id = _parse_chat_id(chat_text) if is_chat_id_text(chat_text) else resolve_chat_id(chat_text, open_database())
    excluded = sorted(load_chat_preferences().excluded_chat_ids | {chat_id})
    config["excluded_chat_ids"] = excluded
    write_config(config)
    return _saved("The chat is now excluded from reading", {"excluded_chat_ids": excluded, **_named_exclusions()})


def _named_exclusions() -> dict:
    """Names of the excluded rooms where the database opens; the ids alone otherwise"""
    if not load_chat_preferences().excluded_chat_ids:
        return {}
    try:
        rooms = list_excluded_rooms(open_database())
    except ProKaTalkError:
        return {}
    return {"excluded_rooms": [{"chat_id": chat_id, "name": name} for chat_id, name in rooms]}


def _find_excluded_chat_id(chat_text: str) -> int:
    """An id, a nickname or the name of exactly one excluded room (whole name first, then a part of it)"""
    preferences = load_chat_preferences()
    if is_chat_id_text(chat_text):
        return int(chat_text)
    if chat_text in preferences.chat_id_by_alias:
        return preferences.chat_id_by_alias[chat_text]
    rooms = list_excluded_rooms(open_database())
    matches = [room for room in rooms if is_same_room_name(room[1], chat_text)]
    matches = matches or [room for room in rooms if does_room_name_contain(room[1], chat_text)]
    if len(matches) == 1:
        return matches[0][0]
    raise ProKaTalkError(
        "chat_name_ambiguous" if matches else "setting_not_found",
        f"{len(matches)} excluded rooms have this name; nothing was changed",
        ["Ask the user which one, then pass its chat id"],
        data={"candidates": [{"chat_id": chat_id, "name": name} for chat_id, name in matches or rooms]},
    )


def _exclude_room_title(title: str) -> CommandResult:
    if not title.strip():
        raise ProKaTalkError("setting_invalid", "A room title cannot be empty", ['pro-katalk config exclude "<room>"'])
    config = _read_valid_config()
    titles = list(load_chat_preferences().excluded_room_titles)
    if not load_chat_preferences().is_room_excluded(title):
        titles.append(title)
    config["excluded_room_titles"] = titles
    write_config(config)
    return _saved("The room is now excluded from reading", {"excluded_room_titles": titles})


def _include_room_title(title: str, confirm_token: str | None) -> CommandResult:
    config = _read_valid_config()
    preferences = load_chat_preferences()
    if not preferences.is_room_excluded(title):
        raise ProKaTalkError("setting_not_found", "This room is not excluded; nothing was changed", ["pro-katalk config show"])
    refusal = check_loosening({"setting": "excluded_room_titles", "readable_again": title}, confirm_token)
    if refusal is not None:
        return refusal
    config["excluded_room_titles"] = [kept for kept in preferences.excluded_room_titles if not is_same_room_name(kept, title)]
    write_config(config)
    return _saved("The room can be read again", {"excluded_room_titles": config["excluded_room_titles"]})


def include_chat(chat_text: str, confirm_token: str | None) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        return _include_room_title(chat_text, confirm_token)
    config = _read_valid_config()
    chat_id = _find_excluded_chat_id(chat_text)
    excluded = load_chat_preferences().excluded_chat_ids
    if chat_id not in excluded:
        raise ProKaTalkError("setting_not_found", "This chat is not excluded; nothing was changed", ["pro-katalk config show"])
    names = {room["chat_id"]: room["name"] for room in _named_exclusions().get("excluded_rooms", [])}
    change = {"setting": "excluded_chat_ids", "readable_again": chat_id}
    if chat_id in names:
        change["room"] = names[chat_id]
    refusal = check_loosening(change, confirm_token)
    if refusal is not None:
        return refusal
    config["excluded_chat_ids"] = sorted(excluded - {chat_id})
    write_config(config)
    return _saved("The chat can be read again", {"excluded_chat_ids": config["excluded_chat_ids"]})


def set_default_reaction(query: str) -> CommandResult:
    config = _read_valid_config()
    cleaned = check_reaction_setting(query)
    config.setdefault("react", {})["default_reaction"] = cleaned
    write_config(config)
    return _saved("The default reaction was saved", {"default_reaction": cleaned})


def set_chat_alias(name: str, chat_id_text: str) -> CommandResult:
    cleaned = name.strip()
    if not cleaned or (cleaned.isascii() and cleaned.isdigit()):
        raise ProKaTalkError("setting_invalid", "A chat alias cannot be empty or all digits", ["pro-katalk config show"])
    config = _read_valid_config()
    config.setdefault("chat_aliases", {})[cleaned] = _parse_chat_id(chat_id_text)
    write_config(config)
    return _saved("The chat alias was saved", {"chat_aliases": config["chat_aliases"]})


def remove_chat_alias(name: str) -> CommandResult:
    config = _read_valid_config()
    if config.get("chat_aliases", {}).pop(name, None) is None:
        raise ProKaTalkError("setting_not_found", "No chat alias has this name; nothing was changed", ["pro-katalk config show"])
    write_config(config)
    return _saved("The chat alias was removed", {"chat_aliases": config["chat_aliases"]})


def reset_settings(confirm_token: str | None) -> CommandResult:
    """Works on a broken file too, without parsing the settings it replaces."""
    change = {
        "setting": "all",
        "to": "defaults: excluded chats become readable, aliases, speaking styles and the own chat title are forgotten, "
              "and reactions no longer ask",
    }
    refusal = check_loosening(change, confirm_token)
    if refusal is not None:
        return refusal
    backup_path = back_up_config()
    write_config(copy.deepcopy(DEFAULT_CONFIG))
    details = {"copy_kept_at": str(backup_path)} if backup_path is not None else {}
    return _saved("The settings are back to their defaults", details)
