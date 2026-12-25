"""mentions: messages that mention the user."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import add_listing_arguments
from pro_katalk.core.command_result import CommandResult, ask_one_more, cut_to_limit, say_if_cut
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.exported_room_listing import list_room_mentions
from pro_katalk.services.shared_items import list_mentions


def _add_arguments(parser) -> None:
    add_listing_arguments(parser)

def _run(arguments) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        return list_room_mentions(arguments.chat, arguments.limit, arguments.since, arguments.until)
    found = list_mentions(arguments.chat, ask_one_more(arguments.limit), arguments.since, arguments.until)
    mentions, is_cut = cut_to_limit(found, arguments.limit)
    return with_freshness(say_if_cut(CommandResult(
        is_ok=True,
        code="mentions_listed",
        summary=f"{len(mentions)} mention(s), newest first",
        data={"mentions": mentions},
    ), is_cut))


COMMAND = CommandSpec(
    name="mentions",
    summary="List messages that mention me",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="links_and_mentions",
)
