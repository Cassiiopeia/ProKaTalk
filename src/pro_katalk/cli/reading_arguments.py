"""The options of read, shared with its older names."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.conversation_reading import DEFAULT_READ_LIMIT, read_conversation


def add_reading_arguments(parser) -> None:
    chat = parser.add_mutually_exclusive_group(required=True)
    chat.add_argument(
        "chat", nargs="?", help="macOS: chat id, alias or name part. Windows: exact room title or registered alias"
    )
    chat.add_argument("--chat", dest="chat_option", metavar="CHAT", help="the same as the positional chat")
    parser.add_argument("--limit", type=int, default=DEFAULT_READ_LIMIT, help="newest N messages; 0 for all")
    parser.add_argument("--since", help="local time, e.g. 2026-12-01 or 2026-12-01T09:30")
    parser.add_argument("--until", help="local time, exclusive")


def run_reading(arguments) -> CommandResult:
    chat = arguments.chat or arguments.chat_option
    return read_conversation(chat, arguments.limit, arguments.since, arguments.until)
