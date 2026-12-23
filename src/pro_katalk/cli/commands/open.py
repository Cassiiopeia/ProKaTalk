"""open: bring up a room's window by its exact title or alias."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.room_window import open_room


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="exact room title or registered alias")


def _run(arguments) -> CommandResult:
    return open_room(arguments.chat)


COMMAND = CommandSpec(
    name="open", summary="Open a closed room (marks it as read; read only looks)",
    run=_run, add_arguments=_add_arguments, feature_key="room_reading",
)
