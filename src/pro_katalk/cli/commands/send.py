"""send: put text, photos, videos or files into one chat, chosen by its exact name or its database id."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.message_sending import send_message


def _add_arguments(parser) -> None:
    parser.add_argument("chat", nargs="?", help="exact room name (leave out with --me)")
    parser.add_argument("text", nargs="?", help="message text")
    parser.add_argument("--file", action="append", default=[], help="photo, video or any file; repeat for several")
    parser.add_argument("--zip", action="store_true", help="send every --file as a zip of the same name (.apk is zipped anyway)")
    parser.add_argument("--me", action="store_true", help="send to the self chat")
    parser.add_argument("--chat-id", type=int, help="send to the room with this id from `chats` (macOS), no room name")
    parser.add_argument("--title", help="with --chat-id: the exact title on screen, for a team chat or unnamed group")
    parser.add_argument("--reply-to", type=int, metavar="LOG_ID",
                        help="log_id of the message this answers: as the assistant, a reaction goes on it first")
    parser.add_argument("--quote", type=int, metavar="LOG_ID",
                        help="send as KakaoTalk's quoted reply to this message (macOS, text only)")
    parser.add_argument("--dry-run", action="store_true", help="find the chat and stop before sending")
    parser.add_argument("--ask", action="store_true", help="never send without --confirm: get the token for a proposed reply")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from confirmation_required, after the user said yes")


def _run(arguments) -> CommandResult:
    if arguments.title is not None and arguments.chat_id is None:
        raise ProKaTalkError("chat_missing", "--title goes with --chat-id; nothing was sent", ["pro-katalk send --help"])
    if arguments.quote is not None and current_platform_name() == PLATFORM_WINDOWS:
        raise ProKaTalkError("not_implemented_on_windows", "Quoted replies are not built for Windows yet; nothing was sent",
                             ["Send without --quote"])
    chat_name, text = arguments.chat, arguments.text
    # With --me or --chat-id the first word is the text, not a room name
    if arguments.me or arguments.chat_id is not None:
        if text is not None or (arguments.me and arguments.chat_id is not None):
            raise ProKaTalkError(
                "chat_and_me", "Give only one of: a room name, --me, --chat-id", ["pro-katalk send --help"]
            )
        chat_name, text = None, chat_name
    elif chat_name is None:
        raise ProKaTalkError("chat_missing", "Give the room name, --me or --chat-id", ["pro-katalk send --help"])
    return send_message(
        chat_name, text, arguments.file, arguments.dry_run, arguments.confirm, arguments.ask, arguments.chat_id,
        arguments.reply_to, arguments.quote,
        arguments.title, is_every_file_zipped=arguments.zip,
    )


COMMAND = CommandSpec(name="send", summary="Send text, photos, videos or files", run=_run, add_arguments=_add_arguments)
