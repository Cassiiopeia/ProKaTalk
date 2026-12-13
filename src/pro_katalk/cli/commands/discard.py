"""discard: delete the captures and downloads taken from chats."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.room_reading import discard_temporary_files


def _add_arguments(parser) -> None:
    pass


def _run(arguments) -> CommandResult:
    return discard_temporary_files()


COMMAND = CommandSpec(
    name="discard", summary="Delete temporary captures and downloads",
    run=_run, add_arguments=_add_arguments, is_system_independent=True,
)
