"""attachments: list a chat's photos and files with size and expiry, or download one. Reads the local database; no app login."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult, ask_one_more, cut_to_limit, say_if_cut
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.attachment_download import download_all_items, download_attachment
from pro_katalk.services.attachment_listing import DEFAULT_ATTACHMENT_LIMIT, list_attachments
from pro_katalk.services.chat_reading import find_self_chat_id
from pro_katalk.services.data_freshness import with_freshness


def _add_arguments(parser) -> None:
    parser.add_argument("chat", nargs="?", help="chat id, alias or name part (leave out with --me)")
    parser.add_argument("--me", action="store_true", help="the chat with yourself")
    parser.add_argument("--save", type=int, metavar="LOG_ID", help="download this message's photo or file (log_id from the list)")
    parser.add_argument("--item", default="1", help="which photo of a multi-photo message, counting from 1, or all")
    parser.add_argument("--to", help="folder for the download (needed with --save; it is created, nothing is overwritten)")
    parser.add_argument("--limit", type=int, default=DEFAULT_ATTACHMENT_LIMIT, help="newest N attachments; 0 for all")


def _resolve_chat(arguments) -> str:
    if arguments.me == bool(arguments.chat):
        raise ProKaTalkError("chat_missing", "Give a chat or --me, one of them", ["pro-katalk attachments --help"])
    return str(find_self_chat_id()) if arguments.me else arguments.chat


def _run(arguments) -> CommandResult:
    if arguments.save is not None:
        if not arguments.to:
            raise ProKaTalkError(
                "destination_missing",
                "Say where to save with --to <folder>",
                ["pro-katalk attachments <chat> --save <log_id> --to <folder>"],
            )
        if arguments.item == "all":
            return download_all_items(_resolve_chat(arguments), arguments.save, arguments.to)
        if not arguments.item.isdecimal():
            raise ProKaTalkError("attachment_item_missing", "--item takes a number or all", ["pro-katalk attachments --help"])
        return download_attachment(_resolve_chat(arguments), arguments.save, int(arguments.item), arguments.to)
    found = list_attachments(_resolve_chat(arguments), ask_one_more(arguments.limit))
    entries, is_cut = cut_to_limit(found, arguments.limit)
    expired_count = sum(1 for entry in entries if entry["is_expired"])
    return with_freshness(say_if_cut(CommandResult(
        is_ok=True,
        code="attachments_listed",
        summary=f"{len(entries)} attachment(s), newest first; {expired_count} expired",
        data={"attachments": entries},
        hints=[
            "Links end about 3 days after sending for photos and videos, 14 for files (is_expired)",
            "Download one with --save <log_id> --to <folder>; an expired one has to be saved in the KakaoTalk app",
        ],
    ), is_cut))


COMMAND = CommandSpec(
    name="attachments",
    summary="List a chat's photos and files with size and expiry",
    run=_run,
    add_arguments=_add_arguments,
    feature_key="attachments",
)
