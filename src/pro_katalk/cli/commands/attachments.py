"""attachments: list a chat's photos and files with size and expiry. Reads the local database; downloads nothing."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.services.attachment_listing import DEFAULT_ATTACHMENT_LIMIT, list_attachments


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="chat id, alias or name part")
    parser.add_argument("--limit", type=int, default=DEFAULT_ATTACHMENT_LIMIT, help="newest N attachments; 0 for all")


def _run(arguments) -> CommandResult:
    entries = list_attachments(arguments.chat, arguments.limit)
    expired_count = sum(1 for entry in entries if entry["is_expired"])
    return CommandResult(
        is_ok=True,
        code="attachments_listed",
        summary=f"{len(entries)} attachment(s), newest first; {expired_count} expired",
        data={"attachments": entries},
        hints=["A link expires about 14 days after sending (is_expired); downloading is not built on macOS yet"],
    )


COMMAND = CommandSpec(
    name="attachments",
    summary="List a chat's photos and files with size and expiry",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="attachments",
)
