"""The room windows kept open for the assistant: opened when it is turned on so, closed once it is no longer on."""

from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.assistant_grants import load_grants
from pro_katalk.services.chat_preferences import load_chat_preferences, load_send_preferences
from pro_katalk.services.confirmation_policy import ACTION_REACT, load_confirmation_policy
from pro_katalk.services.reaction_target import pick_verified_room
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.setting_values import read_setting


def close_ended_windows() -> None:
    """Called as every assistant command starts or ends: a grant can run out between two of them, and its window
    would go on marking messages read. Never stops the command that calls it"""
    try:
        provider = select_chat_screen_provider()
        excluded = load_chat_preferences().excluded_chat_ids
        kept = {chat_id for chat_id, grant in load_grants().items() if grant.keep_window and chat_id not in excluded}
        with hold_screen_lock():
            provider.close_ended_kept_chats(kept)
    except Exception:  # noqa: BLE001 — a locked screen or a closed app must not turn "off" into an error
        return


def _is_reaction_unasked(chat_id: int, room_name: str | None) -> bool:
    """A kept window only pays where the reaction goes on without a question"""
    if read_setting("assistant.call_reaction") == "off":
        return False
    policy = load_confirmation_policy().allowing(chat_id, room_name is None, (ACTION_REACT,))
    return not policy.needs_confirmation(ACTION_REACT, room_name or "", room_name is None, chat_id=chat_id)


def open_kept_window(chat_id: int, room_name: str | None, screen_title: str | None) -> bool:
    """Opened now, so that already the first call is quick. False leaves the usual, slower way: a room that asks,
    shares its title or is always confirmed, or any failure, which never turns "on" into an error"""
    try:
        if not _is_reaction_unasked(chat_id, room_name):
            return False
        preferences = load_send_preferences()
        provider = select_chat_screen_provider()
        with hold_screen_lock(), provider.connect() as screen:
            provider.forget_closed_kept_chat(chat_id)
            picked = pick_verified_room(screen, chat_id, room_name, screen_title, preferences)
            if picked.should_always_confirm or picked.shared_title_proof is not None:
                return False
            with screen.open_chat(picked.row, should_keep_open=True, kept_chat_id=chat_id):
                pass
            return provider.has_kept_chat(chat_id)
    except Exception:  # noqa: BLE001 — the assistant is on already; only the quicker way is missing
        return False


def is_kept_window_left_open(chat_id: int) -> bool:
    """A window of ours that cannot be used now (on another desktop) is still open and still marks messages read"""
    try:
        return select_chat_screen_provider().is_kept_chat_still_open(chat_id)
    except Exception:  # noqa: BLE001 — only the wording depends on it
        return False
