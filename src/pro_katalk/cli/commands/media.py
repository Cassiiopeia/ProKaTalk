"""media: list a room's photos, videos or files, and download one."""

from datetime import date, timedelta

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.platform.room_archive import MEDIA_TAB_FILES, MEDIA_TAB_PHOTOS
from pro_katalk.services.room_reading import list_media, list_media_range, save_media


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="exact room title or registered alias")
    parser.add_argument("--files", action="store_true", help="the file list instead of photos and videos")
    parser.add_argument("--page", type=int, default=1, help="2 and up are older items")
    parser.add_argument("--date", help="all photos and videos of one day (2026-09-28) on one numbered sheet")
    parser.add_argument("--since", help="like --date, from this local time on")
    parser.add_argument("--until", help="local time, exclusive")
    parser.add_argument("--save", nargs=2, type=int, metavar=("X", "Y"), help="download the item at this point")
    parser.add_argument("--to", help="folder for the download (default: the temporary folder)")


def _run(arguments) -> CommandResult:
    tab = MEDIA_TAB_FILES if arguments.files else MEDIA_TAB_PHOTOS
    if arguments.date or arguments.since or arguments.until:
        return _run_range(arguments)
    if arguments.save is None:
        return list_media(arguments.chat, tab, arguments.page)
    return save_media(arguments.chat, tab, arguments.page, *arguments.save, arguments.to)


def _run_range(arguments) -> CommandResult:
    """--date is one whole day; --since and --until give any stretch"""
    is_mixed = arguments.date and (arguments.since or arguments.until)
    if arguments.files or arguments.save or arguments.page > 1 or is_mixed:
        raise ProKaTalkError(
            "usage_error",
            "--date or --since/--until go alone: photos and videos only",
            ['pro-katalk media "<room>" --date <day>'],
        )
    since, until = arguments.since, arguments.until
    if arguments.date:
        parse_time_range(arguments.date, None)
        since = arguments.date
        until = str(date.fromisoformat(arguments.date[:10]) + timedelta(days=1))
    return list_media_range(arguments.chat, since or "1970-01-01", until)


COMMAND = CommandSpec(
    name="media", summary="List and download a room's photos, videos and files", run=_run, add_arguments=_add_arguments
)
