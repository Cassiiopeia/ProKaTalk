"""edit: change the text of one of your own messages."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.own_message_changing import edit_own_message


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="chat id, alias or name part")
    parser.add_argument("log_id", type=int, help="your own text message, from read")
    parser.add_argument("text", help="the new text")
    parser.add_argument("--dry-run", action="store_true", help="find the message and stop")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from confirmation_required, after the user said yes")


def _run(arguments) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        raise ProKaTalkError(
            "not_implemented_on_windows", "edit is not built for Windows yet; nothing was changed",
            ["Do it in KakaoTalk"])
    return edit_own_message(arguments.chat, arguments.log_id, arguments.text, arguments.confirm, arguments.dry_run)


COMMAND = CommandSpec(name="edit", summary="Change the text of one of your own messages", run=_run, add_arguments=_add_arguments)
