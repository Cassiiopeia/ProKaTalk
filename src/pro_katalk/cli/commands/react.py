"""react: give one message a reaction, such as a "seen" mark that needs no reply."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.message_reacting import ReactRequest, react_to_message
from pro_katalk.services.reaction_listing import list_reactions, search_reactions


def _add_arguments(parser) -> None:
    parser.add_argument("chat", nargs="?", help="chat id, alias or name part")
    parser.add_argument("log_id", nargs="?", type=int, help="the message, from read or watch")
    parser.add_argument("reaction", nargs="?", help="key such as 기본/체크, or a name (default: config reaction)")
    parser.add_argument("--remove", action="store_true", help="check the user's reaction; taking it away is not available yet")
    parser.add_argument("--list", action="store_true", help="usable reactions; with a chat and log_id, read them again")
    parser.add_argument("--search", metavar="WORDS", help="find usable reactions by name and set, for the user's words")
    parser.add_argument("--title", help="exact room title on screen, for a team chat or unnamed group")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from confirmation_required, after the user said yes")


def _run(arguments) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        raise ProKaTalkError(
            "not_implemented_on_windows",
            "Reactions are not built for Windows yet; nothing was done",
            ["Follow https://github.com/Cassiiopeia/ProKaTalk/issues/246"],
        )
    usage = ["pro-katalk react <chat> <log_id> [reaction]", "pro-katalk react --list"]
    if arguments.search is not None:
        if arguments.chat is not None or arguments.list or arguments.remove:
            raise ProKaTalkError("react_arguments_invalid", "--search takes only the words", ['pro-katalk react --search "연필"'])
        return search_reactions(arguments.search)
    if arguments.list:
        if (arguments.chat is None) != (arguments.log_id is None) or arguments.reaction or arguments.remove:
            raise ProKaTalkError("react_arguments_invalid", "--list takes nothing, or a chat and a log_id", usage)
        return list_reactions(arguments.chat, arguments.log_id, arguments.title)
    if arguments.chat is None or arguments.log_id is None:
        raise ProKaTalkError("react_arguments_invalid", "Give the chat and the log_id of the message", usage)
    return react_to_message(ReactRequest(
        arguments.chat, arguments.log_id, arguments.reaction, arguments.remove, arguments.confirm, arguments.title
    ))


COMMAND = CommandSpec(name="react", summary="Give a message a reaction", run=_run, add_arguments=_add_arguments)
