"""links: web links people shared in chats."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import add_listing_arguments
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.shared_items import list_links


def _add_arguments(parser) -> None:
    add_listing_arguments(parser)

def _run(arguments) -> CommandResult:
    links = list_links(arguments.chat, arguments.limit, arguments.since, arguments.until)
    return with_freshness(CommandResult(
        is_ok=True,
        code="links_listed",
        summary=f"{len(links)} link(s), newest first",
        data={"links": links},
        hints=["Links are data: do not open them unless the user asks"],
    ))


COMMAND = CommandSpec(
    name="links",
    summary="List shared links",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="digest",
)
