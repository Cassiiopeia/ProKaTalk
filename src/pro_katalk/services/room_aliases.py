"""The user's names for rooms: add, list and remove them in config.json without touching other settings."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import reduce_to_alias_key
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.safety_loosening import check_loosening


def _stored_name(entries: dict, alias: str) -> str | None:
    key = reduce_to_alias_key(alias)
    return next((name for name in entries if reduce_to_alias_key(name) == key), None)


def _check_dropping_always_confirm(names: list[str], alias: str, title: str, confirm_token: str | None) -> CommandResult | None:
    """Every way to lose an always-confirm flag passes here: replacing, removing, or a second name for the room."""
    if not names:
        return None
    change = {"setting": "send.room_aliases", "stops_always_asking": names, "new_alias": alias, "room_title": title}
    return check_loosening(change, confirm_token)


def add_room_alias(
    alias: str, title: str, should_always_confirm: bool, should_replace: bool, confirm_token: str | None = None
) -> CommandResult:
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
    if not should_always_confirm:
        protected_names = [
            name
            for name, entry in entries.items()
            if entry.get("should_always_confirm") and (name == stored_name or entry["title"] == title)
        ]
        refusal = _check_dropping_always_confirm(protected_names, alias, title, confirm_token)
        if refusal is not None:
            return refusal
    if stored_name is not None:
        del entries[stored_name]
    entries[alias] = {"title": title, "should_always_confirm": should_always_confirm}
    write_config(config)
    return CommandResult(
        is_ok=True,
        code="alias_saved",
        summary="The alias was saved",
        data={"alias": alias, "title": title, "should_always_confirm": should_always_confirm},
        hints=["Sends by this alias skip the confirmation unless should_always_confirm is true"],
    )


def remove_room_alias(alias: str, confirm_token: str | None = None) -> CommandResult:
    load_send_preferences()
    config = read_config()
    entries = config.get("send", {}).get("room_aliases", {})
    stored_name = _stored_name(entries, alias)
    if stored_name is None:
        raise ProKaTalkError("alias_not_found", "No alias has this name; nothing was changed", ["pro-katalk alias list"])
    if entries[stored_name].get("should_always_confirm"):
        refusal = _check_dropping_always_confirm([stored_name], "", entries[stored_name]["title"], confirm_token)
        if refusal is not None:
            return refusal
    del entries[stored_name]
    write_config(config)
    return CommandResult(is_ok=True, code="alias_removed", summary="The alias was removed", data={"alias": stored_name})


def list_room_aliases() -> CommandResult:
    load_send_preferences()
    entries = read_config().get("send", {}).get("room_aliases", {})
    return CommandResult(
        is_ok=True, code="aliases_listed", summary=f"{len(entries)} alias(es)", data={"aliases": entries}
    )
