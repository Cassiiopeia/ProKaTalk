"""media: list a room's photos, videos or files, and download one."""

from pro_katalk.cli.command_spec import CommandSpec
from pro_katalk.core.command_result import CommandResult
from pro_katalk.platform.room_archive import MEDIA_TAB_FILES, MEDIA_TAB_PHOTOS
from pro_katalk.services.room_reading import list_media, save_media


def _add_arguments(parser) -> None:
    parser.add_argument("chat", help="exact room title or registered alias")
    parser.add_argument("--files", action="store_true", help="the file list instead of photos and videos")
    parser.add_argument("--page", type=int, default=1, help="2 and up are older items")
    parser.add_argument("--save", nargs=2, type=int, metavar=("X", "Y"), help="download the item at this point")
    parser.add_argument("--to", help="folder for the download (default: the temporary folder)")


def _run(arguments) -> CommandResult:
    tab = MEDIA_TAB_FILES if arguments.files else MEDIA_TAB_PHOTOS
    if arguments.save is None:
        return list_media(arguments.chat, tab, arguments.page)
    return save_media(arguments.chat, tab, arguments.page, *arguments.save, arguments.to)


COMMAND = CommandSpec(
    name="media", summary="List and download a room's photos, videos and files (Windows)", run=_run, add_arguments=_add_arguments
)
