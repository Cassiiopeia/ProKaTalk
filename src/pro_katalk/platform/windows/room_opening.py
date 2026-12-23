"""Open a room that has no window: search the chat list, and open only a single, exactly titled result."""

import time

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.windows import screen_elements
from pro_katalk.platform.windows.chat_window import find_chat_window, list_chat_windows

SEARCH_WAIT_SECONDS = 1.5
OPEN_WAIT_SECONDS = 4.0
POLL_SECONDS = 0.1
# Right edge of the result list that belongs to the scroll bar
SCROLL_BAR_WIDTH = 16


def _not_opened(code: str, summary: str, next_step: str) -> ProKaTalkError:
    return ProKaTalkError(code, f"{summary}; nothing was opened", [next_step])


def raise_if_login_screen(desktop) -> None:
    """A locked or logged-out app has no chat windows; without this a send reads as a wrong room name."""
    if list_chat_windows(desktop):
        return
    for handle in desktop.list_kakaotalk_windows():
        is_main_window = desktop.window_title(handle) == screen_elements.MAIN_WINDOW_TITLE
        if is_main_window and desktop.window_class(handle) != screen_elements.WINDOW_CLASS_NAME:
            raise ProKaTalkError(
                "app_locked_or_logged_out",
                "KakaoTalk shows its login or lock screen; nothing was sent",
                ["Ask the user to log in or unlock it"],
            )


def _find_main_window(desktop) -> int:
    for handle in desktop.list_kakaotalk_windows():
        if desktop.window_title(handle) != screen_elements.MAIN_WINDOW_TITLE:
            continue
        # The login and lock screen has the same title; a name typed there would land in its fields
        if desktop.window_class(handle) != screen_elements.WINDOW_CLASS_NAME:
            raise _not_opened(
                "app_locked_or_logged_out", "KakaoTalk shows its login or lock screen", "Ask the user to log in or unlock it"
            )
        return handle
    raise _not_opened("main_window_hidden", "The KakaoTalk chat list window is not on screen", "Open it, then run again")


def _is_blank(picture) -> bool:
    return all(low == high for low, high in picture.getextrema())


def _count_shown_results(desktop, main_window: int) -> int:
    """0, 1, or 2 meaning more than one: the list is drawn, so only its pixels tell."""
    lists = desktop.list_child_controls(main_window, screen_elements.LIST_CONTROL_CLASS_NAME)
    if len(lists) != 1:
        raise _not_opened("search_not_available", "The search result list was not found", "Run again")
    left, top, right, bottom = desktop.control_box(main_window, lists[0])
    picture = desktop.capture_window(main_window).crop((left, top, right - SCROLL_BAR_WIDTH, bottom))
    result_height = round(screen_elements.SEARCH_RESULT_HEIGHT * desktop.scale(main_window))
    if _is_blank(picture.crop((0, 0, picture.width, result_height))):
        return 0
    return 1 if _is_blank(picture.crop((0, result_height, picture.width, picture.height))) else 2


def _open_search_box(desktop, main_window: int) -> int:
    desktop.focus_control(main_window, main_window)
    scale = desktop.scale(main_window)
    desktop.post_click(main_window, *(round(value * scale) for value in screen_elements.CHAT_TAB_POINT))
    time.sleep(POLL_SECONDS * 3)
    if desktop.foreground_window() != main_window:
        raise _not_opened("search_not_available", "The chat list window could not be brought forward", "Run again")
    desktop.press_search_shortcut()
    time.sleep(SEARCH_WAIT_SECONDS / 2)
    search_box = desktop.focused_control(main_window)
    if desktop.window_class(search_box) != "Edit":
        raise _not_opened("search_not_available", "The search box did not open", "Run again")
    return search_box


def open_room(desktop, title: str) -> bool:
    if find_chat_window(desktop, title) is not None:
        return False
    main_window = _find_main_window(desktop)
    search_box = _open_search_box(desktop, main_window)
    try:
        desktop.set_control_text(search_box, title)
        time.sleep(SEARCH_WAIT_SECONDS)
        result_count = _count_shown_results(desktop, main_window)
        if result_count == 0:
            raise _not_opened("chat_not_found", "No chat has this name", "Ask the user for the exact room title")
        if result_count > 1:
            raise _not_opened(
                "chat_name_ambiguous",
                "The search shows more than one chat",
                "Ask the user to open the right one (double-click it in the chat list), then run again",
            )
        if desktop.foreground_window() != main_window or desktop.focused_control(main_window) != search_box:
            raise _not_opened("search_not_available", "The search box lost the keyboard", "Keep hands off and run again")
        windows_before = {handle for handle, _ in list_chat_windows(desktop)}
        desktop.press_enter()
        _keep_only_the_requested_window(desktop, title, windows_before)
        return True
    finally:
        _close_search_box(desktop, main_window)


def _keep_only_the_requested_window(desktop, title: str, windows_before: set[int]) -> None:
    deadline = time.monotonic() + OPEN_WAIT_SECONDS
    while time.monotonic() < deadline:
        new_handles = [handle for handle, _ in list_chat_windows(desktop) if handle not in windows_before]
        if new_handles:
            if find_chat_window(desktop, title) is not None:
                return
            for handle in new_handles:
                desktop.close_window(handle)
            raise _not_opened("chat_not_found", "The search result has another title", "Ask the user for the exact room title")
        time.sleep(POLL_SECONDS)
    raise _not_opened("chat_not_opened", "No chat window appeared", "Run again")


def _close_search_box(desktop, main_window: int) -> None:
    """Leave the chat list as it was; skipped when another window is in front, where the key would land."""
    desktop.focus_control(main_window, main_window)
    if desktop.foreground_window() == main_window:
        desktop.press_escape()
