"""style: how messages are written for the default, a person or a room."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services import style_settings

# action -> (usage, fewest values, most values, takes --room/--person)
ACTIONS = {
    "show": ("show [room]", 0, 1, False),
    "set": ("set <field> <value> [--room <chat> | --person <name>]", 2, 2, True),
    "unset": ("unset [field] [--room <chat> | --person <name>]", 0, 1, True),
    "preview": ("preview <room>", 1, 1, False),
    "samples": ("samples <room> [--limit N]", 1, 1, False),
}


def _add_arguments(parser) -> None:
    parser.add_argument("action", choices=list(ACTIONS))
    parser.add_argument("values", nargs="*", help="a field and its value, or a room")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--room", metavar="CHAT", help="set or unset for one room: chat id, alias or name part")
    target.add_argument("--person", metavar="NAME", help="set or unset for one person: name or person_id")
    parser.add_argument("--limit", type=int, help="samples: how many of the user's own messages (default 30)")
    parser.add_argument("--confirm", metavar="TOKEN", help="the user's yes to a new assistant name while it is on")


def _run(arguments) -> CommandResult:
    action, values = arguments.action, arguments.values
    usage, fewest, most, takes_target = ACTIONS[action]
    has_target = arguments.room is not None or arguments.person is not None
    if not fewest <= len(values) <= most or (has_target and not takes_target):
        raise ProKaTalkError("style_invalid", "Wrong values for this action", [f"pro-katalk style {usage}"])
    if action == "show":
        return style_settings.show_styles(values[0] if values else None)
    if action == "set":
        return style_settings.set_style(*values, arguments.room, arguments.person, arguments.confirm)
    if action == "unset":
        field_name = values[0] if values else None
        return style_settings.unset_style(field_name, arguments.room, arguments.person, arguments.confirm)
    if action == "preview":
        return style_settings.preview_style(values[0])
    limit = style_settings.DEFAULT_SAMPLE_LIMIT if arguments.limit is None else arguments.limit
    return style_settings.list_style_samples(values[0], limit)


COMMAND = CommandSpec(
    name="style",
    summary="How messages are written, per person or room",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="speaking_style",
)
