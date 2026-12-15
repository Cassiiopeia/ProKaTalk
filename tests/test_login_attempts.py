"""Saved-login safety with a fake login screen: no password is typed unless the login screen is certain, one try per hour."""

from __future__ import annotations

import pytest

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services import login


class FakeLoginScreen:
    def __init__(self, is_login_screen_shown: bool, is_chat_list_shown: bool = False, has_other_device_dialog: bool = False):
        self.is_login_screen_shown_value = is_login_screen_shown
        self.is_chat_list_shown_value = is_chat_list_shown
        self.has_other_device_dialog = has_other_device_dialog
        self.submitted_logins: list[tuple[str, str]] = []

    def is_login_screen_shown(self) -> bool:
        return self.is_login_screen_shown_value

    def is_chat_list_shown(self) -> bool:
        return self.is_chat_list_shown_value

    def raise_if_other_device_dialog_shown(self) -> None:
        if self.has_other_device_dialog:
            raise ProKaTalkError("other_device_login_dialog", "asks to log the other device out")

    def submit_login(self, email: str, password: str) -> bool:
        self.submitted_logins.append((email, password))
        return True


class FakeKeychain:
    def __init__(self):
        self.read_count = 0

    def get_password(self, service: str, entry: str):
        self.read_count += 1
        return "made-up@example.com" if entry == login.EMAIL_ENTRY else "made-up-password"


@pytest.fixture
def keychain(monkeypatch, tmp_path):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    fake = FakeKeychain()
    monkeypatch.setattr(login, "_keychain", lambda: fake)
    return fake


def _use_screen(monkeypatch, screen: FakeLoginScreen) -> FakeLoginScreen:
    monkeypatch.setattr(login, "select_login_screen", lambda: screen)
    return screen


def test_nothing_is_typed_when_the_chat_list_is_shown(monkeypatch, keychain):
    screen = _use_screen(monkeypatch, FakeLoginScreen(is_login_screen_shown=False, is_chat_list_shown=True))
    assert login.log_in().code == "login_not_needed"
    assert screen.submitted_logins == [] and keychain.read_count == 0


def test_nothing_is_typed_when_the_screen_is_unknown_or_asks_about_the_other_device(monkeypatch, keychain):
    unknown = _use_screen(monkeypatch, FakeLoginScreen(is_login_screen_shown=False))
    with pytest.raises(ProKaTalkError) as refused:
        login.log_in()
    assert refused.value.code == "login_state_unknown"
    dialog = _use_screen(monkeypatch, FakeLoginScreen(is_login_screen_shown=True, has_other_device_dialog=True))
    with pytest.raises(ProKaTalkError) as refused:
        login.log_in()
    assert refused.value.code == "other_device_login_dialog"
    assert unknown.submitted_logins == [] and dialog.submitted_logins == []


def test_the_login_is_tried_once_per_hour(monkeypatch, keychain):
    screen = _use_screen(monkeypatch, FakeLoginScreen(is_login_screen_shown=True))
    assert login.log_in().code == "logged_in"
    with pytest.raises(ProKaTalkError) as refused:
        login.log_in()
    assert refused.value.code == "login_attempted_recently"
    assert len(screen.submitted_logins) == 1
