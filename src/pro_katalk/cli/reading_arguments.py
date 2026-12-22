"""The options of read, shared with its older names."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.conversation_reading import DEFAULT_READ_LIMIT, list_photo_messages, read_conversation


def add_reading_arguments(parser) -> None:
    chat = parser.add_mutually_exclusive_group(required=True)
    chat.add_argument(
        "chat", nargs="?", help="macOS: chat id, alias or name part. Windows: exact room title or registered alias"
    )
    chat.add_argument("--chat", dest="chat_option", metavar="CHAT", help="the same as the positional chat")
    parser.add_argument("--limit", type=int, default=DEFAULT_READ_LIMIT, help="newest N messages; 0 for all")
    parser.add_argument("--since", help="local time, e.g. 2026-12-01 or 2026-12-01T09:30")
    parser.add_argument("--until", help="local time, exclusive")
    parser.add_argument("--photos", action="store_true", help="only the photo messages: date, time, sender and count")


def run_reading(arguments) -> CommandResult:
    chat = arguments.chat if arguments.chat is not None else arguments.chat_option
    if not chat.strip():
        raise ProKaTalkError("chat_missing", "The chat name is empty", ["pro-katalk read --help"])
    if arguments.photos:
        return list_photo_messages(chat, arguments.limit, arguments.since, arguments.until)
    return read_conversation(chat, arguments.limit, arguments.since, arguments.until)
