"""history: a room's messages from KakaoTalk's own export."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.room_reading import DEFAULT_HISTORY_LIMIT, read_history


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="exact room title or registered alias")
    parser.add_argument("--limit", type=int, default=DEFAULT_HISTORY_LIMIT, help="newest N messages; 0 for all")
    parser.add_argument("--since", help="only from this date on, YYYY-MM-DD")


def _run(arguments) -> CommandResult:
    return read_history(arguments.chat, arguments.limit, arguments.since)


COMMAND = CommandSpec(name="history", summary="Read a room's text, older messages included (Windows)", run=_run, add_arguments=_add_arguments)
