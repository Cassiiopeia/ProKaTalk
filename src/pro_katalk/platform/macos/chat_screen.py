"""macOS chat screen: search the chat list of the running app and open one chat window."""

import subprocess
import time
from contextlib import contextmanager

import AppKit
import Quartz

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ROOM_KIND_DIRECT, ROOM_KIND_GROUP, ChatRow, Room
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import (
    application_element,
    children_of,
    find_child,
    press,
    read_attribute,
    wait_until,
    write_attribute,
)
from pro_katalk.platform.macos.chat_window import open_chat_window
from pro_katalk.platform.macos.kakaotalk_locations import KAKAOTALK_BUNDLE_IDENTIFIER

WINDOW_WAIT_SECONDS = 5.0
# Time for the list to redraw after the search text changes
SEARCH_SETTLE_SECONDS = 1.5
# The self chat is pinned near the top; reading all rows takes minutes on a large account
SELF_CHAT_ROW_SCAN_LIMIT = 150


def _ensure_screen_unlocked() -> None:
    session = Quartz.CGSessionCopyCurrentDictionary() or {}
    if session.get("CGSSessionScreenIsLocked"):
        raise ProKaTalkError(
            "screen_locked", "The screen is locked, so nothing can be typed", ["Unlock this Mac and run the command again"]
        )


def _running_kakaotalk():
    applications = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(KAKAOTALK_BUNDLE_IDENTIFIER)
    if not applications:
        raise ProKaTalkError("app_not_running", "KakaoTalk is not running", ["Open KakaoTalk, log in, then run again"])
    return applications[0]


def _row_label(row) -> str | None:
    for cell in children_of(row, "AXCell"):
        for label in children_of(cell, "AXStaticText"):
            if read_attribute(label, "AXIdentifier") in screen_elements.CHAT_NAME_LABELS:
                return read_attribute(label, "AXValue")
    return None


def _room_name(label: str) -> str:
    for prefix in screen_elements.KIND_BY_LABEL_PREFIX:
        if label.startswith(prefix):
            return label[len(prefix) :]
    return label


def _room_kind(row, label: str) -> str:
    for prefix, kind in screen_elements.KIND_BY_LABEL_PREFIX.items():
        if label.startswith(prefix):
            return kind
    has_member_count = any(
        read_attribute(child, "AXIdentifier") == screen_elements.MEMBER_COUNT_LABEL
        for cell in children_of(row, "AXCell")
        for child in children_of(cell, "AXStaticText")
    )
    return ROOM_KIND_GROUP if has_member_count else ROOM_KIND_DIRECT


class MacosChatScreen:
    def __init__(self, running_application, application, main_window):
        self._running_application = running_application
        self._application = application
        self._main_window = main_window

    def _list_rows(self) -> list:
        for scroll_area in children_of(self._main_window, "AXScrollArea"):
            table = find_child(scroll_area, "AXTable")
            if table is not None:
                return list(read_attribute(table, "AXRows") or [])
        return []

    def _search_field(self):
        return find_child(self._main_window, "AXTextField", screen_elements.SEARCH_FIELD)

    def _search_button(self):
        for button in children_of(self._main_window, "AXButton"):
            if read_attribute(button, "AXDescription") in screen_elements.SEARCH_BUTTON_LABELS:
                return button
        return None

    def _type_search(self, query: str) -> None:
        if self._search_field() is None:
            button = self._search_button()
            if button is not None:
                press(button)
        field = wait_until(self._search_field, WINDOW_WAIT_SECONDS)
        if field is None or not write_attribute(field, "AXValue", query):
            raise ProKaTalkError(
                "search_box_not_found",
                "The chat search box was not found",
                ["KakaoTalk may have changed its screen: report it in an issue"],
            )
        time.sleep(SEARCH_SETTLE_SECONDS)

    def close_search(self) -> None:
        field = self._search_field()
        if field is None:
            return
        write_attribute(field, "AXValue", "")
        button = self._search_button()
        if button is not None:
            press(button)
        # The full list comes back only after a redraw
        time.sleep(SEARCH_SETTLE_SECONDS)

    def search_chat_rows(self, query: str) -> list[ChatRow]:
        self._type_search(query)
        labelled_rows = ((_row_label(row), row) for row in self._list_rows())
        return [ChatRow(_room_name(label), row) for label, row in labelled_rows if label]

    def find_self_chat_row(self) -> ChatRow | None:
        self.close_search()
        for row in self._list_rows()[:SELF_CHAT_ROW_SCAN_LIMIT]:
            label = _row_label(row)
            if label and label.startswith(screen_elements.SELF_CHAT_PREFIX):
                return ChatRow(_room_name(label), row)
        return None

    def list_all_rooms(self) -> list[Room]:
        self.close_search()
        labelled_rows = ((_row_label(row), row) for row in self._list_rows())
        return [Room(_room_name(label), _room_kind(row, label)) for label, row in labelled_rows if label]

    def open_chat(self, row: ChatRow):
        return open_chat_window(self._running_application, self._application, self._main_window, row)


class MacosChatScreenProvider:
    @contextmanager
    def connect(self):
        _ensure_screen_unlocked()
        running = _running_kakaotalk()
        application = application_element(running.processIdentifier())

        def find_main_window():
            windows = read_attribute(application, "AXWindows") or []
            return next((w for w in windows if read_attribute(w, "AXIdentifier") == screen_elements.MAIN_WINDOW), None)

        # `open` brings back a closed main window as a Dock click does; -g keeps it in the background
        subprocess.run(["open", "-g", "-b", KAKAOTALK_BUNDLE_IDENTIFIER], check=False)
        main_window = wait_until(find_main_window, WINDOW_WAIT_SECONDS)
        chats_tab = main_window and find_child(main_window, "AXButton", screen_elements.CHATS_TAB)
        if chats_tab is None:
            raise ProKaTalkError(
                "chat_list_not_found",
                "The KakaoTalk chat list is not on screen (logged out or locked)",
                ["If logged out: pro-katalk login. If locked: unlock KakaoTalk. Then run again"],
            )
        press(chats_tab)
        screen = MacosChatScreen(running, application, main_window)
        try:
            yield screen
        finally:
            screen.close_search()
