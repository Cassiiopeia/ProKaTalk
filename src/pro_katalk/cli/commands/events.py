"""events: schedules made in KakaoTalk."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import DEFAULT_LISTING_LIMIT
from pro_katalk.core.command_result import CommandResult, ask_one_more, cut_to_limit, say_if_cut
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.room_records import list_events


def _add_arguments(parser) -> None:
    parser.add_argument("--limit", type=int, default=DEFAULT_LISTING_LIMIT, help="latest N by start; 0 for all")
    parser.add_argument("--since", help="starting at or after this local time, e.g. 2026-12-01")
    parser.add_argument("--until", help="starting before this local time")

def _run(arguments) -> CommandResult:
    found = list_events(ask_one_more(arguments.limit), arguments.since, arguments.until)
    events, is_cut = cut_to_limit(found, arguments.limit)
    return with_freshness(say_if_cut(CommandResult(
        is_ok=True,
        code="events_listed",
        summary=f"{len(events)} schedule(s), latest start first",
        data={"events": events},
        hints=["Schedules in board posts are listed by posts"],
    ), is_cut))


COMMAND = CommandSpec(
    name="events",
    summary="List schedules",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="room_records",
)
