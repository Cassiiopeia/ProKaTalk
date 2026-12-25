"""notices: the notice of one room, or of every room that has one."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.listing_arguments import add_listing_arguments
from pro_katalk.core.command_result import CommandResult, ask_one_more, cut_to_limit, say_if_cut
from pro_katalk.services.board_reading import list_notices
from pro_katalk.services.data_freshness import with_freshness


def _add_arguments(parser) -> None:
    add_listing_arguments(parser, has_time_range=False)
    parser.add_argument("--all", action="store_true", dest="has_history", help="earlier notices too, not only the one on top")

def _run(arguments) -> CommandResult:
    found = list_notices(arguments.chat, ask_one_more(arguments.limit), arguments.has_history)
    notices, is_cut = cut_to_limit(found, arguments.limit)
    return with_freshness(say_if_cut(CommandResult(
        is_ok=True,
        code="notices_listed",
        summary=f"{len(notices)} notice(s), newest first",
        data={"notices": notices},
        hints=[
            "An empty list means no notice is stored for that room on this computer",
            "An image or poll notice can have no text: say what kind it is",
        ],
    ), is_cut))


COMMAND = CommandSpec(
    name="notices",
    summary="Show room notices",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="board",
)
