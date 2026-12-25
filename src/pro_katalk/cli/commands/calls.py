"""calls: voice and video call history."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import add_listing_arguments
from pro_katalk.core.command_result import CommandResult, ask_one_more, cut_to_limit, say_if_cut
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.room_records import list_calls


def _add_arguments(parser) -> None:
    add_listing_arguments(parser)

def _run(arguments) -> CommandResult:
    found = list_calls(arguments.chat, ask_one_more(arguments.limit), arguments.since, arguments.until)
    calls, is_cut = cut_to_limit(found, arguments.limit)
    return with_freshness(say_if_cut(CommandResult(
        is_ok=True,
        code="calls_listed",
        summary=f"{len(calls)} call(s), newest first",
        data={"calls": calls},
    ), is_cut))


COMMAND = CommandSpec(
    name="calls",
    summary="List call history",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="room_records",
)
