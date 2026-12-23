"""open and view: a room's window, picked the same way as a send; macOS goes through the chat screen."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name, select_chat_screen_provider
from pro_katalk.services import room_reading
from pro_katalk.services.chat_preferences import load_chat_preferences, load_send_preferences
from pro_katalk.services.chat_selection import PickedRoom, pick_room
from pro_katalk.services.screen_lock import hold_screen_lock

MAXIMUM_VIEW_PAGES = 10
CLOSE_SELF_HINT = "Close this window before opening, viewing or sending to your own chat again"
READ_INSTEAD_HINT = "Opening a room marks its messages as read; to only look, use: pro-katalk read"


def _refuse_excluded(picked: PickedRoom) -> None:
    """Excluded chats are ids on macOS: a room the database cannot identify might be one of them"""
    excluded_chat_ids = load_chat_preferences().excluded_chat_ids
    if not excluded_chat_ids:
        return
    if picked.identity is None or picked.identity.chat_id in excluded_chat_ids:
        raise ProKaTalkError(
            "chat_excluded",
            "The user excluded this room from reading, or it cannot be told apart from an excluded one",
            ["Only if the user asks to read it again: pro-katalk config include <chat_id>"],
        )


def open_room(room_name: str) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        return room_reading.open_room(room_name)
    preferences = load_send_preferences()
    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        picked = pick_room(screen, room_name, preferences)
        _refuse_excluded(picked)
        with screen.open_chat(picked.row, should_keep_open=True):
            pass
    return CommandResult(
        is_ok=True,
        code="room_opened",
        summary="The room is open",
        data={"chat": picked.row.name},
        # A window with the user's own name cannot be told from a friend's, so it blocks the next command
        hints=[room_reading.MODEL_NOTICE, READ_INSTEAD_HINT] + ([CLOSE_SELF_HINT] if picked.row.is_self else []),
    )


def view_room(room_name: str, pages: int) -> CommandResult:
    if current_platform_name() == PLATFORM_WINDOWS:
        return room_reading.view_room(room_name, pages)
    preferences = load_send_preferences()
    folder = room_reading.prepare_temporary_folder()
    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        picked = pick_room(screen, room_name, preferences)
        _refuse_excluded(picked)
        # A window opened for the pictures is closed again
        with screen.open_chat(picked.row) as chat:
            paths = chat.capture_pictures(min(max(pages, 1), MAXIMUM_VIEW_PAGES), folder)
    return CommandResult(
        is_ok=True,
        code="room_captured",
        summary=f"{len(paths)} picture(s), newest screen first",
        data={"chat": picked.row.name, "pictures": [str(path) for path in paths]},
        next_steps=["Look at the pictures, then run: pro-katalk discard"],
        hints=[room_reading.DATA_WARNING, room_reading.MODEL_NOTICE, READ_INSTEAD_HINT],
    )
