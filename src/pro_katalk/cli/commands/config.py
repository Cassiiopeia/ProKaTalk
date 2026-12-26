"""config: change the user's settings, so nobody edits config.json by hand."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services import confirmation_settings, settings

# action -> the values it takes
ACTION_VALUES = {
    "show": [],
    "confirmation": ["on|off"],
    "confirm": ["show|set", "action", "ask|auto|default"],
    "self-chat": ["title"],
    "max-file-size": ["megabytes"],
    "windows-files": ["on|off"],
    "briefing": ["on|off"],
    "exclude": ["chat"],
    "include": ["chat"],
    "chat-alias": ["name", "chat_id"],
    "remove-chat-alias": ["name"],
    "reaction": ["reaction"],
    "reset": [],
}


def _add_arguments(parser) -> None:
    parser.add_argument("action", choices=list(ACTION_VALUES))
    parser.add_argument("values", nargs="*", help="what the action changes")
    parser.add_argument("--confirm", metavar="TOKEN", help="the user's yes to a change that loosens safety")
    parser.add_argument("--room", help="confirm set: only for this room (title, alias, chat id or me)")
    parser.add_argument("--with-rooms", action="store_true", help="when asking again: rooms set to auto ask too")


def _run(arguments) -> CommandResult:
    action, values = arguments.action, arguments.values
    usage = " ".join(["pro-katalk config", action, *(f"<{name}>" for name in ACTION_VALUES[action])])
    is_on_off_action = action in ("confirmation", "windows-files", "briefing")
    if action == "confirm":
        return _run_confirm(arguments)
    if arguments.room is not None:
        raise ProKaTalkError("setting_invalid", "--room belongs to config confirm set", ["pro-katalk config --help"])
    if len(values) != len(ACTION_VALUES[action]) or (is_on_off_action and values[0] not in ("on", "off")):
        raise ProKaTalkError("setting_invalid", "Wrong values for this setting", [usage])
    if action == "reaction" and current_platform_name() == PLATFORM_WINDOWS:
        raise ProKaTalkError("not_implemented_on_windows", "Reactions are not built for Windows yet", ["pro-katalk features"])
    if action == "show":
        return settings.show_settings()
    if action == "reaction":
        return settings.set_default_reaction(values[0])
    if action == "confirmation":
        return confirmation_settings.set_every_confirmation(
            values[0] == "on", arguments.confirm, arguments.with_rooms)
    if action == "briefing":
        return settings.set_briefing_without_asking(values[0] == "on")
    if action == "self-chat":
        return settings.set_self_chat_name(values[0], arguments.confirm)
    if action == "windows-files":
        return settings.set_windows_file_sending(values[0] == "on")
    if action == "max-file-size":
        return settings.set_maximum_file_megabytes(values[0])
    if action == "exclude":
        return settings.exclude_chat(values[0])
    if action == "include":
        return settings.include_chat(values[0], arguments.confirm)
    if action == "chat-alias":
        return settings.set_chat_alias(*values)
    if action == "remove-chat-alias":
        return settings.remove_chat_alias(values[0])
    return settings.reset_settings(arguments.confirm)


def _run_confirm(arguments) -> CommandResult:
    values = arguments.values
    if values == ["show"] and arguments.room is None:
        return confirmation_settings.show_confirmations()
    if len(values) == 3 and values[0] == "set":
        return confirmation_settings.set_confirmation(
            values[1], values[2], arguments.room, arguments.confirm, arguments.with_rooms)
    raise ProKaTalkError(
        "setting_invalid", "Wrong values for this setting",
        ["pro-katalk config confirm show", "pro-katalk config confirm set <action> <ask|auto|default> [--room <room>]"],
    )


COMMAND = CommandSpec(name="config", summary="Show and change settings", run=_run, add_arguments=_add_arguments)
