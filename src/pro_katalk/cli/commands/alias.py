"""alias: the user's own names for rooms, so a send by that name needs no confirmation."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.room_aliases import add_room_alias, list_room_aliases, remove_room_alias


def _add_arguments(parser) -> None:
    parser.add_argument("action", choices=["add", "list", "remove"])
    parser.add_argument("alias", nargs="?", help="what the user calls the room")
    parser.add_argument("title", nargs="?", help="exact room title (add only)")
    parser.add_argument("--me", action="store_true", help="the alias means your own chat (add only, no title)")
    parser.add_argument("--always-confirm", action="store_true", help="ask before every send to this room")
    parser.add_argument("--replace", action="store_true", help="point an existing alias to another room")
    parser.add_argument("--confirm", metavar="TOKEN", help="the user's yes to dropping an always-confirm flag")


def _run(arguments) -> CommandResult:
    if arguments.action == "list":
        return list_room_aliases()
    if arguments.alias is None:
        raise ProKaTalkError("alias_incomplete", "Give the alias", ["pro-katalk alias --help"])
    if arguments.action == "remove":
        return remove_room_alias(arguments.alias, arguments.confirm)
    return add_room_alias(
        arguments.alias, arguments.title or "", arguments.always_confirm, arguments.replace, arguments.confirm, arguments.me
    )


COMMAND = CommandSpec(
    name="alias", summary="Name rooms so sends to them need no confirmation", run=_run, add_arguments=_add_arguments
)
