"""chats: list chat rooms, newest first. Reads the local database; needs no KakaoTalk login."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.chat_reading import DEFAULT_CHAT_LIMIT, list_chats
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.room_lookup import find_chats


def _add_arguments(parser) -> None:
    parser.add_argument("name", nargs="?", help="only rooms with this in the title, or with such a person in them")
    parser.add_argument("--limit", type=int, default=DEFAULT_CHAT_LIMIT, help="how many chats to list (0 or less for all)")


def _run(arguments) -> CommandResult:
    if arguments.name:
        chats = find_chats(arguments.name, arguments.limit)
    else:
        chats = [chat.to_json_dict() for chat in list_chats(arguments.limit)]
    return with_freshness(CommandResult(
        is_ok=True,
        code="chats_listed",
        summary=f"{len(chats)} chat(s), newest first",
        data={"chats": chats},
        next_steps=['pro-katalk read "<chat id or name part>"'],
    ))


COMMAND = CommandSpec(name="chats", summary="List chat rooms, newest first", run=_run, add_arguments=_add_arguments)
