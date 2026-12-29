"""answer: a reaction and a reply to one message in one window; inside an assistant grant without asking."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.assistant_answering import answer


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="chat id, alias or name part")
    parser.add_argument("log_id", type=int, help="the message being answered, from assistant wait or read")
    parser.add_argument("text", nargs="?", help="the answer; without it only the reaction")
    parser.add_argument("--quote", action="store_true", help="as KakaoTalk's quoted reply")
    parser.add_argument("--working", action="store_true", help="the short note that it takes a while (config)")
    parser.add_argument("--title", help="exact title on screen, for a team chat or unnamed group (asked once)")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from a preview, after the user said yes")


def _run(arguments) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        raise ProKaTalkError(
            "not_implemented_on_windows", "The assistant is not built for Windows yet; nothing was done", [])
    if arguments.working and (arguments.text or arguments.quote):
        raise ProKaTalkError("assistant_arguments_invalid", "--working takes no text; nothing was done", [])
    return answer(
        arguments.chat, arguments.log_id, arguments.text, arguments.quote, arguments.title, arguments.confirm,
        arguments.working)


COMMAND = CommandSpec(
    name="answer", summary="React to and answer one message", run=_run, add_arguments=_add_arguments,
    feature_key="assistant",
)
