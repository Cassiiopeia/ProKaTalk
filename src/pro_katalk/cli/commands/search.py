"""search: find messages containing a text, across all chats or one chat."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult, ask_one_more, cut_to_limit, say_if_cut
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.chat_reading import DEFAULT_MESSAGE_LIMIT
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.exported_room_listing import search_room
from pro_katalk.services.message_search import describe_matches, search_messages


def _add_arguments(parser) -> None:
    parser.add_argument("query", nargs="?", default="", help="text to look for (may be left out with --sender or --since)")
    parser.add_argument("--chat", help="macOS: limit to one chat (id or name part). Windows: exact room title, required")
    parser.add_argument("--sender", help='name part of who wrote it, or "me"')
    parser.add_argument("--since", help="local time, e.g. 2026-12-01 or 2026-12-01T09:30")
    parser.add_argument("--until", help="local time, exclusive")
    parser.add_argument("--limit", type=int, default=DEFAULT_MESSAGE_LIMIT, help="newest N matches (0 or less for all)")
    parser.add_argument("--context", type=int, default=0, help="also N messages before and after each match")


def _run(arguments) -> CommandResult:
    if not (arguments.query or arguments.sender or arguments.since or arguments.until):
        raise ProKaTalkError("search_condition_missing", "Say what to look for", ["pro-katalk search --help"])
    if current_platform_name() == PLATFORM_WINDOWS:
        return search_room(
            arguments.query, arguments.chat, arguments.limit,
            arguments.sender, arguments.since, arguments.until, arguments.context,
        )
    found = search_messages(
        arguments.query, arguments.chat, ask_one_more(arguments.limit),
        sender=arguments.sender, since=arguments.since, until=arguments.until,
    )
    messages, is_cut = cut_to_limit(found, arguments.limit)
    return with_freshness(say_if_cut(CommandResult(
        is_ok=True,
        code="messages_found",
        summary=f"{len(messages)} match(es), newest first",
        data={"messages": describe_matches(messages, arguments.context)},
    ), is_cut))


COMMAND = CommandSpec(name="search", summary="Search messages", run=_run, add_arguments=_add_arguments, feature_key="search")
