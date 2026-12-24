"""The user's settings, changed by command: show and change config.json without touching other settings."""

import copy

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.core.reaction_catalog import build_keys, find_matches
from pro_katalk.core.room_name_matching import is_same_room_name
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import is_chat_id_text, load_chat_preferences, load_send_preferences
from pro_katalk.services.chat_reading import resolve_chat_id
from pro_katalk.services.config_file import back_up_config, read_config, write_config
from pro_katalk.services.reaction_preferences import load_cached_catalog, load_reaction_preferences
from pro_katalk.services.safety_loosening import check_loosening


def _read_valid_config() -> dict:
    """A broken file stops here instead of being rewritten."""
    load_send_preferences()
    load_chat_preferences()
    load_reaction_preferences()
    return read_config()


def _saved(summary: str, data: dict) -> CommandResult:
    return CommandResult(is_ok=True, code="setting_saved", summary=summary, data=data)


def _parse_chat_id(text: str) -> int:
    if not is_chat_id_text(text):
        raise ProKaTalkError("setting_invalid", "A chat id is a whole number", ["pro-katalk chats"])
    return int(text)


def show_settings() -> CommandResult:
    send_preferences, chat_preferences = load_send_preferences(), load_chat_preferences()
    reaction_preferences = load_reaction_preferences()
    return CommandResult(
        is_ok=True,
        code="settings_shown",
        summary="The current settings",
        data={
            "requires_confirmation": send_preferences.requires_confirmation,
            "self_chat_name": send_preferences.self_chat_name,
            "should_look_without_asking": should_look_without_asking(),
            "maximum_file_megabytes": send_preferences.maximum_file_megabytes,
            "should_try_windows_file_sending": send_preferences.should_try_windows_file_sending,
            "room_aliases": read_config().get("send", {}).get("room_aliases", {}),
            "chat_aliases": chat_preferences.chat_id_by_alias,
            "excluded_chat_ids": sorted(chat_preferences.excluded_chat_ids),
            "excluded_room_titles": list(chat_preferences.excluded_room_titles),
            "default_reaction": reaction_preferences.default_reaction,
            "auto_reaction_chat_ids": sorted(reaction_preferences.auto_chat_ids),
        },
    )


def set_send_confirmation(is_required: bool, confirm_token: str | None) -> CommandResult:
    config = _read_valid_config()
    if not is_required and load_send_preferences().requires_confirmation:
        change = {"setting": "send.requires_confirmation", "from": True, "to": False}
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    config.setdefault("send", {})["requires_confirmation"] = is_required
    write_config(config)
    return _saved(f"Send confirmation is {'on' if is_required else 'off'}", {"requires_confirmation": is_required})


def should_look_without_asking() -> bool:
    """Only an exact true: the user's choice to be briefed without being asked first"""
    assistant = read_config().get("assistant", {})
    return isinstance(assistant, dict) and assistant.get("should_look_without_asking") is True


def set_briefing_without_asking(is_on: bool) -> CommandResult:
    config = _read_valid_config()
    config.setdefault("assistant", {})["should_look_without_asking"] = is_on
    write_config(config)
    state_text = "without asking first" if is_on else "only after asking"
    return _saved(f"The briefing is now shown {state_text}", {"should_look_without_asking": is_on})


def set_self_chat_name(title: str) -> CommandResult:
    config = _read_valid_config()
    config.setdefault("send", {})["self_chat_name"] = title
    write_config(config)
    return _saved("The title of the user's own chat was saved", {"self_chat_name": title})


def set_maximum_file_megabytes(megabytes_text: str) -> CommandResult:
    if not megabytes_text.isdecimal() or int(megabytes_text) < 1:
        raise ProKaTalkError("setting_invalid", "The limit is a whole number of megabytes, 1 or more", ["pro-katalk config show"])
    config = _read_valid_config()
    config.setdefault("send", {})["maximum_file_megabytes"] = int(megabytes_text)
    write_config(config)
    return _saved("The largest file one send may carry was saved", {"maximum_file_megabytes": int(megabytes_text)})


def set_windows_file_sending(is_on: bool) -> CommandResult:
    config = _read_valid_config()
    config.setdefault("send", {})["should_try_windows_file_sending"] = is_on
    write_config(config)
    state_text = "on" if is_on else "off"
    return _saved(f"File sending on Windows was turned {state_text}", {"should_try_windows_file_sending": is_on})


def exclude_chat(chat_text: str) -> CommandResult:
    """A chat id on macOS; a room title on Windows, which has no ids"""
    if current_platform_name() == PLATFORM_WINDOWS:
        return _exclude_room_title(chat_text)
    config = _read_valid_config()
    excluded = sorted(load_chat_preferences().excluded_chat_ids | {_parse_chat_id(chat_text)})
    config["excluded_chat_ids"] = excluded
    write_config(config)
    return _saved("The chat is now excluded from reading", {"excluded_chat_ids": excluded})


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
    chat_id = _parse_chat_id(chat_text)
    excluded = load_chat_preferences().excluded_chat_ids
    if chat_id not in excluded:
        raise ProKaTalkError("setting_not_found", "This chat is not excluded; nothing was changed", ["pro-katalk config show"])
    change = {"setting": "excluded_chat_ids", "readable_again": chat_id}
    refusal = check_loosening(change, confirm_token)
    if refusal is not None:
        return refusal
    config["excluded_chat_ids"] = sorted(excluded - {chat_id})
    write_config(config)
    return _saved("The chat can be read again", {"excluded_chat_ids": config["excluded_chat_ids"]})


def set_default_reaction(query: str) -> CommandResult:
    """Checked against the saved list when there is one, else when it is first used"""
    config = _read_valid_config()
    cleaned = query.strip()
    if not cleaned:
        raise ProKaTalkError("setting_invalid", "A reaction cannot be empty", ["pro-katalk react --list"])
    entries = load_cached_catalog()
    if entries:
        matches, keys = find_matches(entries, cleaned), build_keys(entries)
        if len(matches) != 1:
            raise ProKaTalkError(
                "reaction_name_ambiguous" if matches else "reaction_not_available",
                "Not exactly one usable reaction has this name; nothing was changed",
                ["pro-katalk react --list"],
                data={"candidates": [keys[index] for index in matches]},
            )
        cleaned = keys[matches[0]]
    config.setdefault("react", {})["default_reaction"] = cleaned
    write_config(config)
    return _saved("The default reaction was saved", {"default_reaction": cleaned})


def set_auto_reaction(is_on: bool, chat_selector: str, confirm_token: str | None) -> CommandResult:
    """On lets the agent react in that chat without asking, so it takes the user's yes; off applies at once"""
    config = _read_valid_config()
    chat_id = resolve_chat_id(chat_selector, open_database())
    chat_ids = set(load_reaction_preferences().auto_chat_ids)
    if is_on and chat_id not in chat_ids:
        refusal = check_loosening({"setting": "react.auto_chat_ids", "reacts_without_asking": chat_id}, confirm_token)
        if refusal is not None:
            return refusal
    chat_ids = chat_ids | {chat_id} if is_on else chat_ids - {chat_id}
    config.setdefault("react", {})["auto_chat_ids"] = sorted(chat_ids)
    write_config(config)
    state_text = "on" if is_on else "off"
    return _saved(f"Automatic reaction is {state_text} for this chat", {"chat_id": chat_id, "is_auto_reaction_on": is_on})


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
        "to": "defaults: excluded chats become readable, aliases and the own chat title are forgotten",
    }
    refusal = check_loosening(change, confirm_token)
    if refusal is not None:
        return refusal
    backup_path = back_up_config()
    write_config(copy.deepcopy(DEFAULT_CONFIG))
    details = {"copy_kept_at": str(backup_path)} if backup_path is not None else {}
    return _saved("The settings are back to their defaults", details)
