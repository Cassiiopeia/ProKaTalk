"""forward: share messages of one chat into another with KakaoTalk's own share function (macOS)."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.message_forwarding import ForwardRequest, forward_messages


def _add_arguments(parser) -> None:
    parser.add_argument("chat", nargs="?", help="source chat id, alias or name part (leave out with --from-me)")
    parser.add_argument("log_ids", nargs="*", type=int, help="messages to forward (log_id from attachments or read)")
    parser.add_argument("--from-me", action="store_true", help="the source is the chat with yourself")
    parser.add_argument("--last", action="store_true", help="the last bundle: attachments one person posted together")
    parser.add_argument("--since", help="every attachment from this local time, e.g. 2026-12-01T09:30")
    parser.add_argument("--until", help="until this local time, exclusive")
    parser.add_argument("--sender", help="only this sender's attachments, as shown by attachments; me for your own")
    parser.add_argument("--to", metavar="ROOM", help="exact name or alias of the target room")
    parser.add_argument("--me", action="store_true", help="forward to the chat with yourself")
    parser.add_argument("--to-chat-id", type=int, help="target room id from `chats`, for rooms sharing a name")
    parser.add_argument("--dry-run", action="store_true", help="show what would be shared, touch nothing")
    parser.add_argument("--ask", action="store_true", help="never share without --confirm")
    parser.add_argument("--again", action="store_true", help="share even what was already shared to that room")
    parser.add_argument("--confirm", metavar="TOKEN", help="token from confirmation_required, after the user said yes")


def _run(arguments) -> CommandResult:
    chat, log_ids = arguments.chat, list(arguments.log_ids)
    # With --from-me the first word is a log id, not a chat
    if arguments.from_me and chat is not None and chat.isdecimal():
        chat, log_ids = None, [int(chat), *log_ids]
    return forward_messages(ForwardRequest(
        chat, arguments.from_me, log_ids, arguments.last, arguments.since, arguments.until, arguments.sender,
        arguments.to, arguments.me, arguments.to_chat_id, arguments.dry_run, arguments.ask, arguments.again,
        arguments.confirm,
    ))


COMMAND = CommandSpec(
    name="forward", summary="Forward messages to another room with KakaoTalk's own share",
    run=_run, add_arguments=_add_arguments, feature_key="forward",
)
