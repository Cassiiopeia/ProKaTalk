"""Login screen: the port every OS implements to tell whether the app is logged out and to log in."""

from typing import Protocol


class LoginScreen(Protocol):
    def is_login_screen_shown(self) -> bool:
        """True only when the login screen is certain: logging in elsewhere signs other devices out."""
        ...

    def submit_login(self, email: str, password: str) -> bool:
        """One attempt; True when the chat list appeared."""
        ...
