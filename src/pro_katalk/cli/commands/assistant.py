"""assistant: let the assistant answer in a room until a time, and wait for its call."""

from datetime import datetime

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.commands.watch import parse_duration, parse_until
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.assistant_grants import CALLERS_ME, MODE_CALLED, MODES, REACT_MINE, REACT_TARGETS
from pro_katalk.services.assistant_room import show_log, show_status, turn_off, turn_on
from pro_katalk.services.assistant_waiting import DEFAULT_WAIT_SECONDS, wait_for_call

END_OF_DAY = "24:00"
SUB_COMMANDS = ("on", "off", "status", "wait", "log")


def _parse_end(text: str) -> int:
    """24:00 is the end of today"""
    if text == END_OF_DAY:
        return int(datetime.now().astimezone().replace(hour=23, minute=59, second=59, microsecond=0).timestamp())
    return parse_until(text)


def _add_arguments(parser) -> None:
    parser.add_argument("action", choices=SUB_COMMANDS)
    parser.add_argument("chat", nargs="?", help="chat id, alias or name part")
    parser.add_argument("--until", type=_parse_end, help="on: HH:MM, 24:00 or an ISO time")
    parser.add_argument("--callers", default=CALLERS_ME, help="on: me, anyone, or names and sender ids with commas")
    parser.add_argument("--mode", choices=MODES, default=MODE_CALLED,
                        help="on: called (default), or all: what others write is handed over too")
    parser.add_argument("--react", choices=REACT_TARGETS, default=REACT_MINE, help="on: whose messages get a reaction")
    parser.add_argument("--keep-window", action="store_true",
                        help="on: keep the room's window open for a quicker reaction (new messages show as read)")
    parser.add_argument("--title", help="exact title on screen, for a team chat or unnamed group (asked once)")
    parser.add_argument("--timeout", type=parse_duration, default=DEFAULT_WAIT_SECONDS, help="wait: 90s, 9m (default)")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from a preview, after the user said yes")


def _usage_error(usage: str) -> ProKaTalkError:
    return ProKaTalkError("assistant_arguments_invalid", "Wrong arguments; nothing was done", [usage])


def _run(arguments) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        raise ProKaTalkError(
            "not_implemented_on_windows", "The assistant is not built for Windows yet; nothing was done", [])
    action = arguments.action
    if action == "on":
        if arguments.chat is None or arguments.until is None:
            raise _usage_error('pro-katalk assistant on <chat> --until 24:00 [--title "<title>"]')
        return turn_on(
            arguments.chat, arguments.until, arguments.callers, arguments.react, arguments.title, arguments.confirm,
            arguments.mode, arguments.keep_window)
    if action == "off":
        return turn_off(arguments.chat)
    if action == "status":
        return show_status()
    if action == "log":
        return show_log()
    return wait_for_call(arguments.chat, arguments.timeout)


COMMAND = CommandSpec(
    name="assistant", summary="Answer when called in a room the user turned it on for", run=_run,
    add_arguments=_add_arguments, feature_key="assistant",
)
