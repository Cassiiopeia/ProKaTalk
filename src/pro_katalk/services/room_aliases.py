"""The user's names for rooms: add, list and remove them in config.json without touching other settings."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import is_same_room_name, reduce_to_alias_key
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.confirmation_policy import ACTION_SEND_TEXT, MODE_ASK, load_confirmation_policy
from pro_katalk.services.confirmation_settings import actions_left_on_auto
from pro_katalk.services.safety_loosening import check_loosening


def _stored_name(entries: dict, alias: str) -> str | None:
    key = reduce_to_alias_key(alias)
    return next((name for name in entries if reduce_to_alias_key(name) == key), None)


def _is_same_target(entry: dict, title: str, is_self_chat: bool) -> bool:
    if is_self_chat or entry.get("is_self_chat"):
        return bool(entry.get("is_self_chat")) == is_self_chat
    return is_same_room_name(entry["title"], title)


def _is_already_approved(entry: dict, title: str, is_self_chat: bool) -> bool:
    """Exact title only: a yes for one title says nothing about a look-alike one"""
    if entry.get("should_always_confirm"):
        return False
    return _is_same_target(entry, title, is_self_chat) if is_self_chat else entry.get("title") == title


def _check_alias_loosening(
    entries: dict, stored_name: str | None, alias: str, title: str, is_self_chat: bool,
    should_always_confirm: bool, is_confirmation_required: bool, confirm_token: str | None,
) -> CommandResult | None:
    """A flag may be lost (replace, second name) and an unflagged name makes a room send without asking"""
    stops_asking = []
    for name, entry in entries.items():
        is_same_room = _is_same_target(entry, title, is_self_chat)
        is_replaced = name == stored_name and not (should_always_confirm and is_same_room)
        if entry.get("should_always_confirm") and (is_replaced or (is_same_room and not should_always_confirm)):
            stops_asking.append(name)
    is_already_unasked = any(_is_already_approved(entry, title, is_self_chat) for entry in entries.values())
    starts_unasked = not should_always_confirm and is_confirmation_required and not is_already_unasked
    if not stops_asking and not starts_unasked:
        return None
    change = {
        "setting": "send.room_aliases", "stops_always_asking": stops_asking, "new_alias": alias,
        "room_title": "(your own chat)" if is_self_chat else title, "sends_without_asking": starts_unasked,
    }
    if stops_asking:
        change["settings_that_then_stop_asking"] = sorted({
            action for name in stops_asking
            for action in actions_left_on_auto(entries[name].get("title", ""), bool(entries[name].get("is_self_chat")))
        })
    return check_loosening(change, confirm_token)


def add_room_alias(
    alias: str, title: str, should_always_confirm: bool, should_replace: bool, confirm_token: str | None = None,
    is_self_chat: bool = False,
) -> CommandResult:
    if not reduce_to_alias_key(alias) or bool(title) == is_self_chat:
        raise ProKaTalkError("alias_incomplete", "Give the alias and either the room title or --me", ["pro-katalk alias --help"])
    load_send_preferences()  # a broken file stops here instead of being rewritten
    config = read_config()
    entries = config.setdefault("send", {}).setdefault("room_aliases", {})
    stored_name = _stored_name(entries, alias)
    if stored_name is not None and not should_replace:
        raise ProKaTalkError(
            "alias_exists",
            "This alias already points to a room; nothing was changed",
            ["Show the user both titles; add --replace only if they want it changed"],
            data={"alias": stored_name, "title": entries[stored_name].get("title", "(your own chat)")},
        )
    refusal = _check_alias_loosening(
        entries, stored_name, alias, title, is_self_chat, should_always_confirm,
        load_confirmation_policy().default_mode(ACTION_SEND_TEXT) == MODE_ASK,
        confirm_token,
    )
    if refusal is not None:
        return refusal
    if stored_name is not None:
        del entries[stored_name]
    target = {"is_self_chat": True} if is_self_chat else {"title": title}
    entries[alias] = {**target, "should_always_confirm": should_always_confirm}
    write_config(config)
    return CommandResult(
        is_ok=True,
        code="alias_saved",
        summary="The alias was saved",
        data={"alias": alias, **target, "should_always_confirm": should_always_confirm},
        hints=["Sends by this alias skip the confirmation unless the room is always-confirm"],
    )


def remove_room_alias(alias: str, confirm_token: str | None = None) -> CommandResult:
    load_send_preferences()
    config = read_config()
    entries = config.get("send", {}).get("room_aliases", {})
    stored_name = _stored_name(entries, alias)
    if stored_name is None:
        raise ProKaTalkError("alias_not_found", "No alias has this name; nothing was changed", ["pro-katalk alias list"])
    if entries[stored_name].get("should_always_confirm"):
        change = {
            "setting": "send.room_aliases", "stops_always_asking": [stored_name],
            "room_title": entries[stored_name].get("title", "(your own chat)"),
            "settings_that_then_stop_asking": actions_left_on_auto(
                entries[stored_name].get("title", ""), bool(entries[stored_name].get("is_self_chat"))),
        }
        refusal = check_loosening(change, confirm_token)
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
