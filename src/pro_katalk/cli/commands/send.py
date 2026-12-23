"""send: put text, photos, videos or files into one chat, chosen by its exact name."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.message_sending import send_message


def _add_arguments(parser) -> None:
    parser.add_argument("chat", nargs="?", help="exact room name (leave out with --me)")
    parser.add_argument("text", nargs="?", help="message text")
    parser.add_argument("--file", action="append", default=[], help="photo, video or any file; repeat for several")
    parser.add_argument("--me", action="store_true", help="send to the self chat")
    parser.add_argument("--dry-run", action="store_true", help="find the chat and stop before sending")
    parser.add_argument("--ask", action="store_true", help="never send without --confirm: get the token for a proposed reply")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from confirmation_required, after the user said yes")


def _run(arguments) -> CommandResult:
    chat_name, text = arguments.chat, arguments.text
    # With --me the first word is the text, not a room name
    if arguments.me:
        if text is not None:
            raise ProKaTalkError("chat_and_me", "Give a room name or --me, not both", ["pro-katalk send --me \"text\""])
        chat_name, text = None, chat_name
    elif chat_name is None:
        raise ProKaTalkError("chat_missing", "Give the room name or --me", ["pro-katalk send --help"])
    return send_message(chat_name, text, arguments.file, arguments.dry_run, arguments.confirm, arguments.ask)


COMMAND = CommandSpec(name="send", summary="Send text, photos, videos or files", run=_run, add_arguments=_add_arguments)
