"""Login screen: the port every OS implements to tell whether the app is logged out and to log in."""

from typing import Protocol


class LoginScreen(Protocol):
    def is_app_running(self) -> bool:
        """False only when the app is certainly not running."""
        ...

    def has_network_connection(self) -> bool | None:
        """Whether the running app is connected to anything; None when it cannot be told. Nothing is opened."""
        ...

    def is_app_responding(self, timeout_seconds: float) -> bool | None:
        """False when the running app answers no read in time; None when it cannot be told."""
        ...

    def is_login_screen_shown(self) -> bool:
        """True only when the login screen is certain: logging in elsewhere signs other devices out."""
        ...

    def is_chat_list_shown(self) -> bool:
        """True when the chat list is on screen, so the app is logged in."""
        ...

    def read_sign_in_state(self) -> bool | None:
        """Signed in, signed out, or None when the screen does not tell; nothing is opened or pressed."""
        ...

    def close_logged_out_notice(self) -> None:
        """Closes the one-button notice that another device logged this one out, only when it is certain."""
        ...

    def is_wrong_password_shown(self) -> bool:
        """The login form says the account or password is wrong; the text can be left from an earlier try."""
        ...

    def raise_if_other_device_dialog_shown(self) -> None:
        """Raises other_device_login_dialog for the log-the-other-device-out question; Windows also raises
        login_dialog_open for the logged-out notice it cannot close."""
        ...

    def can_take_over(self) -> bool:
        """Whether the other-device question can be confirmed here with certainty."""
        ...

    def cancel_other_device_question(self) -> None:
        """Cancels a question left open, so the login can be typed again; nothing else is pressed."""
        ...

    def clear_password_field(self) -> bool:
        """Empties the password field of the login form; False when the form is not there to empty."""
        ...

    def submit_login(self, email: str, password: str, is_take_over: bool = False) -> str:
        """One attempt > succeeded, rejected, rejected_after_question, question_open or unanswered. is_take_over confirms the
        other-device question; without it nothing is pressed and the person gets a short time to answer."""
        ...
