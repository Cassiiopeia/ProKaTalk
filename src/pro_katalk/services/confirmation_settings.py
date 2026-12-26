"""config confirm: show what asks and what does not, and change it. Asking less takes the user's yes."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.room_name_matching import is_same_room_name
from pro_katalk.services.config_file import read_config, write_config
from pro_katalk.services.confirmation_policy import (
    ACTION_SEND_TEXT,
    ACTIONS,
    ACTIONS_OF_OLD_SWITCH,
    MODE_ASK,
    MODE_AUTO,
    MODES,
    SELF_ROOM_KEY,
    ConfirmationPolicy,
    load_confirmation_policy,
)
from pro_katalk.services.safety_loosening import check_loosening

# Removes a setting, so the order below it applies again
MODE_DEFAULT = "default"
# What --room takes for the chat with yourself
SELF_ROOM_WORD = "me"


def show_confirmations() -> CommandResult:
    policy = load_confirmation_policy()
    asks = [action for action in ACTIONS if policy.default_mode(action) == MODE_ASK]
    unasked = [action for action in ACTIONS if action not in asks]
    named = sorted(policy.preferences.room_aliases)
    always = sorted(name for name, alias in policy.preferences.room_aliases.items() if alias.should_always_confirm)
    table = "\n".join((
        "| Asks first | " + (", ".join(asks) or "nothing") + " |",
        "|---|---|",
        "| Does not ask | " + (", ".join(unasked) or "nothing") + " |",
    ))
    return CommandResult(
        is_ok=True, code="confirmations_shown", summary="What needs the user's yes",
        data={
            "asks": asks,
            "does_not_ask": unasked,
            "table_markdown": table,
            "rooms": policy.modes_by_room,
            # A text sent by one of these names goes out unasked, unless the room is always-confirm
            "names_that_send_text_unasked": [name for name in named if name not in always],
            "always_confirm_names": always,
        },
    )


def _room_key(policy: ConfirmationPolicy, room: str) -> str:
    """"me" or an alias of the own chat > SELF_ROOM_KEY, another alias > its title, else the title as given"""
    alias = policy.preferences.find_room_alias(room)
    if room == SELF_ROOM_WORD or (alias and alias.is_self_chat):
        return SELF_ROOM_KEY
    return alias.title if alias else room


def _asked_ways(policy: ConfirmationPolicy, action: str, key: str | None) -> list[bool]:
    """Whether it asks, for each way the room can be named: by its title and, when it has one, by its alias"""
    if key is None:
        return [policy.default_mode(action) == MODE_ASK]
    is_self_chat = key == SELF_ROOM_KEY
    has_alias = any(
        alias.is_self_chat if is_self_chat else is_same_room_name(alias.title, key)
        for alias in policy.preferences.room_aliases.values()
    )
    return [policy.needs_confirmation(action, key, is_self_chat, is_by_alias)
            for is_by_alias in ((False, True) if has_alias else (False,))]


def _is_loosened(before: ConfirmationPolicy, after: ConfirmationPolicy, action: str, key: str | None) -> bool:
    ways = zip(_asked_ways(before, action, key), _asked_ways(after, action, key), strict=True)
    return any(did_ask and not does_ask for did_ask, does_ask in ways)


def _changed_config(action: str, mode: str, key: str | None) -> dict:
    config = read_config()
    confirm = config.setdefault("confirm", {})
    entry = confirm if key is None else confirm.setdefault("rooms", {}).setdefault(key, {})
    if mode == MODE_DEFAULT:
        entry.pop(action, None)
    else:
        entry[action] = mode
    if key is not None and not entry:
        del confirm["rooms"][key]
    return config


def set_confirmation(action: str, mode: str, room: str | None, confirm_token: str | None) -> CommandResult:
    if action not in ACTIONS or mode not in (*MODES, MODE_DEFAULT) or (room is not None and not room.strip()):
        raise ProKaTalkError(
            "setting_invalid", "Wrong values for this setting",
            [f"pro-katalk config confirm set <{'|'.join(ACTIONS)}> <ask|auto|default> [--room <room>]"],
        )
    before = load_confirmation_policy()
    key = None if room is None else _room_key(before, room)
    config = _changed_config(action, mode, key)
    after = ConfirmationPolicy(
        {name: value for name, value in config["confirm"].items() if name != "rooms"},
        config["confirm"].get("rooms", {}),
        before.preferences,
    )
    if _is_loosened(before, after, action, key):
        change = {"setting": "confirm", "action": action, "room": key or "every room", "from": MODE_ASK, "to": MODE_AUTO}
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    write_config(config)
    hints = []
    if key is not None and before.is_always_confirm(key, key == SELF_ROOM_KEY) and mode == MODE_AUTO:
        hints.append("This room is always-confirm, which wins: it still asks")
    if action == ACTION_SEND_TEXT and mode == MODE_ASK and before.preferences.room_aliases and key is None:
        hints.append("A text sent by a room's name still goes out unasked; set that room to ask to change it")
    return CommandResult(
        is_ok=True, code="setting_saved", summary=f"{action}: {mode} ({key or 'every room'})",
        data={"action": action, "mode": mode, "room": key}, hints=hints,
    )


def set_every_confirmation(is_required: bool, confirm_token: str | None) -> CommandResult:
    """The old on/off switch: off covers what it always covered, on also asks before forwarding"""
    before = load_confirmation_policy()
    wanted = {action: MODE_ASK for action in ACTIONS} if is_required else {
        action: MODE_AUTO for action in ACTIONS_OF_OLD_SWITCH}
    loosened = [action for action, mode in wanted.items() if mode == MODE_AUTO and before.default_mode(action) == MODE_ASK]
    if loosened:
        change = {"setting": "confirm", "actions": loosened, "from": MODE_ASK, "to": MODE_AUTO}
        refusal = check_loosening(change, confirm_token)
        if refusal is not None:
            return refusal
    config = read_config()
    config.setdefault("confirm", {}).update(wanted)
    # The old key is folded into the settings by action, so there is one place to read
    config.setdefault("send", {}).pop("requires_confirmation", None)
    write_config(config)
    return CommandResult(
        is_ok=True, code="setting_saved", summary=f"Confirmation is {'on' if is_required else 'off'}",
        data={"requires_confirmation": is_required, "confirm": wanted},
    )
