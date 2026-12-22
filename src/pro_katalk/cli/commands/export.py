"""export: write one chat to a CSV or Excel file."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.services.chat_export import export_chat
from pro_katalk.services.data_freshness import with_freshness


def _add_arguments(parser) -> None:
    parser.add_argument("--chat", required=True, help="macOS: alias, chat id, or a part of the chat name. Windows: exact room title or registered alias")
    parser.add_argument("--output", required=True, help="file ending in .csv or .xlsx")
    parser.add_argument("--since", help="local time, e.g. 2026-12-01")
    parser.add_argument("--until", help="local time, exclusive")
    parser.add_argument("--force", action="store_true", help="overwrite an existing file")


COMMAND = CommandSpec(
    name="export",
    summary="Export one chat to CSV or Excel",
    run=lambda a: with_freshness(export_chat(a.chat, a.output, a.since, a.until, a.force)),
    add_arguments=_add_arguments,
)
