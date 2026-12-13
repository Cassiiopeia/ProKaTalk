"""The user's names for rooms: add, list and remove them in config.json without touching other settings."""

import json
import os

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_config_folder
from pro_katalk.core.room_name_matching import reduce_to_alias_key
from pro_katalk.services.chat_preferences import CONFIG_FILE_NAME, load_send_preferences, read_config


def _write_config(config: dict) -> None:
    """Written beside, then swapped in: a half-written config.json would lose the user's settings."""
    folder = resolve_config_folder()
    folder.mkdir(parents=True, exist_ok=True)
    temporary_path = folder / f"{CONFIG_FILE_NAME}.new"
    temporary_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary_path, folder / CONFIG_FILE_NAME)


def _stored_name(entries: dict, alias: str) -> str | None:
    key = reduce_to_alias_key(alias)
    return next((name for name in entries if reduce_to_alias_key(name) == key), None)


def add_room_alias(alias: str, title: str, should_always_confirm: bool, should_replace: bool) -> CommandResult:
    if not reduce_to_alias_key(alias) or not title:
        raise ProKaTalkError("alias_incomplete", "Give both the alias and the room title", ["pro-katalk alias --help"])
    load_send_preferences()  # a broken file stops here instead of being rewritten
    config = read_config()
    entries = config.setdefault("send", {}).setdefault("room_aliases", {})
    stored_name = _stored_name(entries, alias)
    if stored_name is not None and not should_replace:
        raise ProKaTalkError(
            "alias_exists",
            "This alias already points to a room; nothing was changed",
            ["Show the user both titles; add --replace only if they want it changed"],
            data={"alias": stored_name, "title": entries[stored_name]["title"]},
        )
    if stored_name is not None:
        del entries[stored_name]
    entries[alias] = {"title": title, "should_always_confirm": should_always_confirm}
    _write_config(config)
    return CommandResult(
        is_ok=True,
        code="alias_saved",
        summary="The alias was saved",
        data={"alias": alias, "title": title, "should_always_confirm": should_always_confirm},
        hints=["Sends by this alias skip the confirmation unless should_always_confirm is true"],
    )


def remove_room_alias(alias: str) -> CommandResult:
    load_send_preferences()
    config = read_config()
    entries = config.get("send", {}).get("room_aliases", {})
    stored_name = _stored_name(entries, alias)
    if stored_name is None:
        raise ProKaTalkError("alias_not_found", "No alias has this name; nothing was changed", ["pro-katalk alias list"])
    del entries[stored_name]
    _write_config(config)
    return CommandResult(is_ok=True, code="alias_removed", summary="The alias was removed", data={"alias": stored_name})


def list_room_aliases() -> CommandResult:
    load_send_preferences()
    entries = read_config().get("send", {}).get("room_aliases", {})
    return CommandResult(
        is_ok=True, code="aliases_listed", summary=f"{len(entries)} alias(es)", data={"aliases": entries}
    )
