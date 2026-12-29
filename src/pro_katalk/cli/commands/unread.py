"""unread: rooms with unread messages and what they say. Nothing is marked as read."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.unread_reading import DEFAULT_UNREAD_PER_ROOM, DEFAULT_UNREAD_ROOM_LIMIT, list_unread


def _add_arguments(parser) -> None:
    parser.add_argument("chat", nargs="?", help="only this room: chat id, alias or name part")
    parser.add_argument("--limit", type=int, default=DEFAULT_UNREAD_ROOM_LIMIT, help="newest N unread rooms; 0 for all")
    parser.add_argument("--per-room", type=int, default=DEFAULT_UNREAD_PER_ROOM, help="newest N of each room; 0 for all")

def _run(arguments) -> CommandResult:
    rooms, room_total = list_unread(arguments.limit, arguments.per_room, arguments.chat)
    hints = ["Reading here marks nothing as read"]
    partly_shown = [room for room in rooms if room["shown_count"] < room["unread_count"]]
    if partly_shown:
        hints.append("Not every unread message is here: tell the user how many of how many you read "
                     "(shown_count of unread_count) and offer more (unread <chat> --per-room 0)")
    return with_freshness(CommandResult(
        is_ok=True,
        code="unread_listed",
        summary=f"{len(rooms)} of {room_total} room(s) with unread messages",
        data={"rooms": rooms, "room_total": room_total},
        hints=hints,
    ))


COMMAND = CommandSpec(
    name="unread",
    summary="Show unread messages by room",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="digest",
)
