"""view: pictures of a room's chat window, to see images and layout."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.room_window import view_room


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="exact room title or registered alias")
    parser.add_argument("--pages", type=int, default=1, help="screens to capture, scrolling up")


def _run(arguments) -> CommandResult:
    return view_room(arguments.chat, arguments.pages)


COMMAND = CommandSpec(
    name="view", summary="Capture a room's chat window (marks it as read; read only looks)",
    run=_run, add_arguments=_add_arguments, feature_key="room_reading",
)
