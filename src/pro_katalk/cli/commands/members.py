"""members: who is in one room."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.data_freshness import with_freshness
from pro_katalk.services.room_records import list_members


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="chat id, alias or name part")
    parser.add_argument("--name", help="only names containing this text")

def _run(arguments) -> CommandResult:
    chat_name, names, member_count = list_members(arguments.chat, arguments.name)
    return with_freshness(CommandResult(
        is_ok=True,
        code="members_listed",
        summary=f"{len(names)} name(s) of {member_count} member(s)",
        data={"chat": chat_name, "members": names, "member_count": member_count},
    ))


COMMAND = CommandSpec(
    name="members",
    summary="List the people in a room",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="room_records",
)
