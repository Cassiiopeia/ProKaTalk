"""macOS chat screen: search the chat list of the running app and open one chat window."""

import time
from contextlib import contextmanager

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ROOM_KIND_DIRECT, ROOM_KIND_GROUP, ChatRow, Room
from pro_katalk.platform.macos import screen_elements, user_session
from pro_katalk.platform.macos.accessibility import (
    application_element,
    children_of,
    ensure_accessibility_permission,
    find_child,
    press,
    read_attribute,
    wait_until,
    write_attribute,
)
from pro_katalk.platform.macos.chat_window import (
    close_kept_chat,
    find_kept_chat,
    is_usable_kept_window,
    open_chat_window,
    windows_titled,
)
from pro_katalk.platform.macos.kakaotalk_application import (
    WINDOW_WAIT_SECONDS,
    find_main_window,
    is_other_device_dialog_shown,
    other_device_login_error,
    running_kakaotalk,
)
from pro_katalk.platform.macos.own_window_record import (
    forget_kept_window,
    is_surely_gone,
    list_kept_chat_ids,
    mark_kept_window_closed,
    read_kept_window,
)

# Time for the list to redraw after the search text changes
SEARCH_SETTLE_SECONDS = 1.5
# A search is read only after the row count stayed the same this long
LIST_STABLE_SECONDS = 0.6
LIST_POLL_SECONDS = 0.15
SEARCH_CHANGE_WAIT_SECONDS = 2.5
# KakaoTalk ignores text written right after the search box appears: typed again this many times
SEARCH_TYPE_ATTEMPTS = 3
# Longer lists than this must change when searched; a short list may match entirely
UNFILTERED_LIST_TOLERATED_ROWS = 30
# The self chat is pinned near the top; reading all rows takes minutes on a large account
SELF_CHAT_ROW_SCAN_LIMIT = 150


def _ensure_screen_unlocked() -> None:
    if user_session.is_screen_locked():
        raise ProKaTalkError(
            "screen_locked", "The screen is locked, so nothing can be typed", ["Unlock this Mac and run the command again"]
        )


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


def _member_count(row) -> int | None:
    for cell in children_of(row, "AXCell"):
        for child in children_of(cell, "AXStaticText"):
            if read_attribute(child, "AXIdentifier") == screen_elements.MEMBER_COUNT_LABEL:
                digits = str(read_attribute(child, "AXValue") or "").replace(",", "")
                return int(digits) if digits.isdigit() else None
    return None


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
    can_list_unopened_rooms = True
    can_send_files = True
    can_share_messages = True
    missing_room_next_step = "pro-katalk rooms --refresh finds names written in special letters"

    def __init__(self, running_application, application, main_window):
        self._running_application = running_application
        self._application = application
        self._main_window = main_window
        self._last_query = ""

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
        if field is None:
            raise self._search_box_not_found()
        self._write_search(field, "")
        full_row_count = self._wait_for_stable_row_count()
        for _attempt in range(SEARCH_TYPE_ATTEMPTS):
            self._write_search(field, query)
            if self._wait_for_stable_row_count(changed_from=full_row_count) != full_row_count:
                return
            self._write_search(field, "")
        self._write_search(field, query)
        if full_row_count > UNFILTERED_LIST_TOLERATED_ROWS:
            raise ProKaTalkError(
                "chat_search_not_filtered",
                "The chat list did not narrow to the search; nothing was done",
                ["Keep hands off the Mac and run the command again"],
            )

    def _write_search(self, field, text: str) -> None:
        if not write_attribute(field, "AXValue", text):
            raise self._search_box_not_found()

    @staticmethod
    def _search_box_not_found() -> ProKaTalkError:
        return ProKaTalkError(
            "search_box_not_found",
            "The chat search box was not found",
            ["KakaoTalk may have changed its screen: report it in an issue"],
        )

    def _wait_for_stable_row_count(self, changed_from: int | None = None) -> int:
        """Row count once it stopped moving; waits for it to leave changed_from first (up to a limit)"""
        deadline = time.monotonic() + SEARCH_CHANGE_WAIT_SECONDS
        row_count, stable_since = len(self._list_rows()), time.monotonic()
        while True:
            time.sleep(LIST_POLL_SECONDS)
            latest_count, now = len(self._list_rows()), time.monotonic()
            if latest_count != row_count:
                row_count, stable_since = latest_count, now
                deadline = max(deadline, now + SEARCH_CHANGE_WAIT_SECONDS)
            is_waiting_for_change = changed_from is not None and row_count == changed_from and now < deadline
            if now - stable_since >= LIST_STABLE_SECONDS and not is_waiting_for_change:
                return row_count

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
        self._last_query = query
        self._type_search(query)
        labelled_rows = ((_row_label(row), row) for row in self._list_rows())
        return [
            ChatRow(_room_name(label), row, member_count=_member_count(row)) for label, row in labelled_rows if label
        ]

    def has_open_window(self, room_name: str) -> bool:
        return bool(windows_titled(self._application, room_name))

    def find_self_chat_row(self, self_chat_name: str) -> ChatRow | None:
        self.close_search()
        for row in self._list_rows()[:SELF_CHAT_ROW_SCAN_LIMIT]:
            label = _row_label(row)
            if label and label.startswith(screen_elements.SELF_CHAT_PREFIX):
                return ChatRow(_room_name(label), row, is_self=True)
        return None

    def list_all_rooms(self) -> list[Room]:
        self.close_search()
        labelled_rows = ((_row_label(row), row) for row in self._list_rows())
        return [Room(_room_name(label), _room_kind(row, label)) for label, row in labelled_rows if label]

    def _find_row_again(self, row: ChatRow) -> ChatRow | None:
        """The same room read from the list again; None unless exactly one row carries its name."""
        if row.is_self:
            fresh_row = self.find_self_chat_row(row.name)
            return fresh_row if fresh_row and fresh_row.name == row.name else None
        same_name_rows = [found for found in self.search_chat_rows(self._last_query) if found.name == row.name]
        return same_name_rows[0] if len(same_name_rows) == 1 else None

    def open_chat(self, row: ChatRow, should_keep_open: bool = False, kept_chat_id: int | None = None):
        return open_chat_window(
            self._running_application,
            self._application,
            self._main_window,
            row,
            lambda: self._find_row_again(row),
            should_keep_open,
            kept_chat_id,
        )


class MacosChatScreenProvider:
    @contextmanager
    def kept_chat(self, chat_id: int):
        """The window kept open for that room, used without touching the chat list; None when it is not ours to use
        now (closed, moved, another of the same name, or the user is writing in it)"""
        _ensure_screen_unlocked()
        ensure_accessibility_permission()
        running = running_kakaotalk()
        application = application_element(running.processIdentifier())
        yield find_kept_chat(running, application, chat_id)

    def has_kept_chat(self, chat_id: int) -> bool:
        """Whether our window can be found now: one the user had open already is never ours, and one the app does
        not list cannot be used"""
        record = read_kept_window(chat_id)
        if not record or record.get("is_closed_by_user"):
            return False
        running = running_kakaotalk()
        return is_usable_kept_window(running, application_element(running.processIdentifier()), record)

    def is_kept_chat_still_open(self, chat_id: int) -> bool:
        """Recorded and not surely gone: open even when the app does not list it"""
        record = read_kept_window(chat_id)
        return bool(record) and not is_surely_gone(running_kakaotalk(), record)

    def forget_closed_kept_chat(self, chat_id: int) -> None:
        """A new grant: an earlier "the user closed it" no longer holds. A window of ours that still exists stays
        recorded"""
        record = read_kept_window(chat_id)
        if not record:
            return
        if is_surely_gone(running_kakaotalk(), record):
            forget_kept_window(chat_id)
        else:
            mark_kept_window_closed(chat_id, False)

    def close_ended_kept_chats(self, active_chat_ids: set[int]) -> None:
        """Windows this tool opened for rooms the assistant is no longer on in"""
        ended = [chat_id for chat_id in list_kept_chat_ids() if chat_id not in active_chat_ids]
        if not ended:
            return
        running = running_kakaotalk()
        application = application_element(running.processIdentifier())
        for chat_id in ended:
            close_kept_chat(running, application, chat_id)

    @contextmanager
    def connect(self):
        _ensure_screen_unlocked()
        ensure_accessibility_permission()
        running = running_kakaotalk()
        application = application_element(running.processIdentifier())
        main_window = find_main_window(running)
        chats_tab = main_window and find_child(main_window, "AXButton", screen_elements.CHATS_TAB)
        if chats_tab is None:
            if is_other_device_dialog_shown(running):
                raise other_device_login_error()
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
