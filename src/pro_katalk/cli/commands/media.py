"""media: list a room's photos, videos or files, and download one."""

from datetime import date, timedelta

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.local_time import parse_time_range
from pro_katalk.core.platform_names import PLATFORM_MACOS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.platform.room_archive import MEDIA_TAB_FILES, MEDIA_TAB_PHOTOS
from pro_katalk.services import database_media, room_reading


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="exact room title or registered alias")
    parser.add_argument("--files", action="store_true", help="the file list instead of photos and videos")
    parser.add_argument("--page", type=int, default=1, help="2 and up are older items")
    parser.add_argument("--date", help="all photos and videos of one day (2026-09-28) on one numbered sheet")
    parser.add_argument("--since", help="like --date, from this local time on")
    parser.add_argument("--until", help="local time, exclusive")
    parser.add_argument(
        "--save", nargs="+", metavar="N",
        help="item numbers (3,5); on Windows without --date: a point X Y on the picture"
    )
    parser.add_argument("--save-all", action="store_true", help="with --date: download every item of it")
    parser.add_argument("--to", help="folder for the download (default: the temporary folder)")


def _run(arguments) -> CommandResult:
    tab = MEDIA_TAB_FILES if arguments.files else MEDIA_TAB_PHOTOS
    if arguments.date or arguments.since or arguments.until:
        return _run_range(arguments)
    if arguments.save_all:
        raise ProKaTalkError(
            "usage_error", "--save-all goes with --date or --since", ['pro-katalk media "<room>" --date <day> --save-all']
        )
    if arguments.save is None:
        return _media_source().list_media(arguments.chat, tab, arguments.page)
    if current_platform_name() == PLATFORM_MACOS:
        return database_media.save_media(arguments.chat, tab, _read_numbers(arguments.save), arguments.to)
    point = _read_numbers(arguments.save)
    if len(point) != 2:
        raise ProKaTalkError("usage_error", "--save takes X Y here", ['pro-katalk media "<room>" --save X Y'])
    return room_reading.save_media(arguments.chat, tab, arguments.page, *point, arguments.to)


def _media_source():
    """macOS answers from the database, Windows from the app's drawer"""
    return database_media if current_platform_name() == PLATFORM_MACOS else room_reading


def _read_numbers(values: list[str]) -> list[int]:
    """ "3,5" and "3 5" alike"""
    try:
        return [int(part) for value in values for part in value.split(",") if part]
    except ValueError:
        raise ProKaTalkError("usage_error", "--save takes numbers", ["pro-katalk media --help"]) from None


def _run_range(arguments) -> CommandResult:
    """--date is one whole day; --since and --until give any stretch"""
    is_mixed = arguments.date and (arguments.since or arguments.until)
    if arguments.files or arguments.page > 1 or is_mixed:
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
    since = since or "1970-01-01"
    if arguments.save_all:
        return _media_source().save_media_range(arguments.chat, since, until, None, arguments.to)
    if arguments.save:
        return _media_source().save_media_range(arguments.chat, since, until, _read_numbers(arguments.save), arguments.to)
    return _media_source().list_media_range(arguments.chat, since, until)


COMMAND = CommandSpec(
    name="media", summary="List and download a room's photos, videos and files", run=_run, add_arguments=_add_arguments
)
