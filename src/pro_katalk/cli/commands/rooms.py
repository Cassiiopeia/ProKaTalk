"""rooms: room names from the app screen, cached so later lookups are instant."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.room_cache import list_rooms


def _add_arguments(parser) -> None:
    parser.add_argument("query", nargs="?", help="only names containing this")
    parser.add_argument("--refresh", action="store_true", help="read the whole chat list again")
    parser.add_argument("--all", action="store_true", help="every name (the default shows the newest 50)")


COMMAND = CommandSpec(
    name="rooms",
    summary="List room names (cached; no database needed)",
    run=lambda arguments: list_rooms(arguments.query, arguments.refresh, arguments.all),
    add_arguments=_add_arguments,
)
