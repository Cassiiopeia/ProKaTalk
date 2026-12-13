"""history: the older name of read; it keeps its own result code."""

from dataclasses import replace

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.reading_arguments import add_reading_arguments, run_reading
from pro_katalk.core.command_result import CommandResult


def _run(arguments) -> CommandResult:
    return replace(run_reading(arguments), code="history_read")


COMMAND = CommandSpec(
    name="history",
    summary="Same as read, answering history_read",
    run=_run,
    add_arguments=add_reading_arguments,
    feature_key="read_messages",
)
