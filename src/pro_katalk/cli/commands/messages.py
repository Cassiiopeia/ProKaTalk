"""messages: the older name of read."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.cli.reading_arguments import add_reading_arguments, run_reading

COMMAND = CommandSpec(
    name="messages",
    summary="Same as read",
    run=run_reading,
    add_arguments=add_reading_arguments,
    feature_key="read_messages",
)
