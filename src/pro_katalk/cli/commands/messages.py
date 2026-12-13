"""messages: read one chat's messages from the local database, oldest first."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.chat_reading import DEFAULT_MESSAGE_LIMIT, read_messages


def _add_arguments(parser) -> None:
    parser.add_argument("--chat", required=True, help="chat id, or a part of the chat name")
    parser.add_argument("--limit", type=int, default=DEFAULT_MESSAGE_LIMIT, help="newest N messages")
    parser.add_argument("--since", help="local time, e.g. 2026-12-01 or 2026-12-01T09:30")
    parser.add_argument("--until", help="local time, exclusive")


def _run(arguments) -> CommandResult:
    messages = read_messages(arguments.chat, arguments.limit, arguments.since, arguments.until)
    return CommandResult(
        is_ok=True,
        code="messages_read",
        summary=f"{len(messages)} message(s), oldest first",
        data={"messages": [message.to_json_dict() for message in messages]},
    )


COMMAND = CommandSpec(name="messages", summary="Read one chat's messages", run=_run, add_arguments=_add_arguments, feature_key="read_chats")
