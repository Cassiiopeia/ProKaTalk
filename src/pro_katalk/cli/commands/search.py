"""search: find messages containing a text, across all chats or one chat."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.chat_reading import DEFAULT_MESSAGE_LIMIT, search_messages
from pro_katalk.services.data_freshness import with_freshness


def _add_arguments(parser) -> None:
    parser.add_argument("query", help="text to look for")
    parser.add_argument("--chat", help="limit to one chat (id or name part)")
    parser.add_argument("--limit", type=int, default=DEFAULT_MESSAGE_LIMIT, help="newest N matches (0 or less for all)")


def _run(arguments) -> CommandResult:
    messages = search_messages(arguments.query, arguments.chat, arguments.limit)
    return with_freshness(CommandResult(
        is_ok=True,
        code="messages_found",
        summary=f"{len(messages)} match(es), newest first",
        data={"messages": [message.to_json_dict() for message in messages]},
    ))


COMMAND = CommandSpec(name="search", summary="Search messages", run=_run, add_arguments=_add_arguments, feature_key="read_chats")
