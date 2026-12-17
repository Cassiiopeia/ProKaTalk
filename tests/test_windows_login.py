"""The Windows login screen types the saved login only into a certain login form, and never leaves it behind."""

from __future__ import annotations

import pytest

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.windows import login_screen, screen_elements
from pro_katalk.platform.windows.login_screen import WindowsLoginScreen

MAIN, EMAIL, PASSWORD = 1, 11, 12


class FakeLoginDesktop:
    def __init__(self, window_class="EVA_Window", fields=(EMAIL, PASSWORD), other_texts=()):
        self.window_class_value = window_class
        self.fields = list(fields)
        self.texts = {EMAIL: "", PASSWORD: ""}
        self.other_texts = list(other_texts)
        self.foreground = self.focused = 0
        self.enter_pressed = 0
        self.clipboard_used = False
        self.logs_in = True

    def list_kakaotalk_windows(self):
        return [MAIN]

    def window_title(self, handle):
        return screen_elements.MAIN_WINDOW_TITLE

    def window_class(self, handle):
        return self.window_class_value

    def window_texts(self, handle):
        return self.other_texts

    def list_child_controls(self, handle, class_name, visible_only=True):
        return list(self.fields) if class_name == screen_elements.LOGIN_EDIT_CLASS_NAME else []

    def click_control(self, window, control):
        pass

    def control_text_length(self, handle):
        return len(self.texts[handle])

    def is_password_control(self, handle):
        return handle == PASSWORD

    def focus_control(self, window, control):
        self.foreground, self.focused = window, control

    def foreground_window(self):
        return self.foreground

    def focused_control(self, window):
        return self.focused

    def control_text(self, handle):
        return self.texts[handle]

    def set_control_text(self, handle, text):
        self.texts[handle] = text

    def press_enter(self):
        self.enter_pressed += 1
        if self.logs_in:
            self.window_class_value = screen_elements.WINDOW_CLASS_NAME  # the chat list replaces the form


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(login_screen, "LOGIN_RESULT_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(login_screen, "FOCUS_WAIT_SECONDS", 0.0)


def test_a_certain_login_form_is_filled_in_place_and_submitted():
    desktop = FakeLoginDesktop()
    screen = WindowsLoginScreen(desktop)
    assert screen.is_login_screen_shown() and not screen.is_chat_list_shown()
    assert screen.submit_login("made-up@example.com", "made-up-password") is True
    assert desktop.enter_pressed == 1 and screen.is_chat_list_shown() and not desktop.clipboard_used


def test_a_failed_login_leaves_no_password_in_the_form():
    desktop = FakeLoginDesktop()
    desktop.logs_in = False
    assert WindowsLoginScreen(desktop).submit_login("made-up@example.com", "made-up-password") is False
    assert desktop.texts[PASSWORD] == ""


def test_a_lock_screen_or_the_chat_list_is_never_taken_for_the_login_form():
    lock = WindowsLoginScreen(FakeLoginDesktop(fields=(PASSWORD,)))
    assert not lock.is_login_screen_shown()
    with pytest.raises(ProKaTalkError) as refused:
        lock.submit_login("a", "b")
    assert refused.value.code == "login_form_not_found"
    assert not WindowsLoginScreen(FakeLoginDesktop(window_class=screen_elements.WINDOW_CLASS_NAME)).is_login_screen_shown()


def test_the_other_device_dialog_is_reported():
    screen = WindowsLoginScreen(FakeLoginDesktop(other_texts=["이 계정은 다른 기기에서 로그인 중입니다"]))
    with pytest.raises(ProKaTalkError) as reported:
        screen.raise_if_other_device_dialog_shown()
    assert reported.value.code == "other_device_login_dialog"
