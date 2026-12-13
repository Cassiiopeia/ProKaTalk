"""read: one chat's messages, oldest first, on macOS and Windows."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.reading_arguments import add_reading_arguments, run_reading

COMMAND = CommandSpec(name="read", summary="Read one chat's messages", run=run_reading, add_arguments=add_reading_arguments)
