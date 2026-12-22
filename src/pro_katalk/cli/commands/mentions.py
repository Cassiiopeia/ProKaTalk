"""mentions: messages that mention the user."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import add_listing_arguments
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.shared_items import list_mentions


def _add_arguments(parser) -> None:
    add_listing_arguments(parser)

def _run(arguments) -> CommandResult:
    mentions = list_mentions(arguments.chat, arguments.limit, arguments.since, arguments.until)
    return with_freshness(CommandResult(
        is_ok=True,
        code="mentions_listed",
        summary=f"{len(mentions)} mention(s), newest first",
        data={"mentions": mentions},
    ))


COMMAND = CommandSpec(
    name="mentions",
    summary="List messages that mention me",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="digest",
)
