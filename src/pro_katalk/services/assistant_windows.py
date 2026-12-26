"""The room windows kept open for the assistant: opened when it is turned on so, closed once it is no longer on."""

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.assistant_grants import load_grants
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.reaction_target import pick_verified_room
from pro_katalk.services.screen_lock import hold_screen_lock


def close_ended_windows() -> None:
    """Never stops the command that calls it: a window left open is only untidy"""
    try:
        provider = select_chat_screen_provider()
        kept = {chat_id for chat_id, grant in load_grants().items() if grant.keep_window}
        with hold_screen_lock():
            provider.close_ended_kept_chats(kept)
    except Exception:  # noqa: BLE001 — a locked screen or a closed app must not turn "off" into an error
        return


def open_kept_window(chat_id: int, room_name: str | None, screen_title: str | None) -> bool:
    """Opened now, so that already the first call is quick. A room that shares its title or always asks is left
    closed, and a failure only means the usual, slower way"""
    preferences = load_send_preferences()
    try:
        with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
            picked = pick_verified_room(screen, chat_id, room_name, screen_title, preferences)
            if picked.should_always_confirm or picked.shared_title_proof is not None:
                return False
            with screen.open_chat(picked.row, should_keep_open=True, kept_chat_id=chat_id):
                return True
    except ProKaTalkError:
        return False
