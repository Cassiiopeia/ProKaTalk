"""Windows login screen: the saved login goes straight into the app's own fields, never through the clipboard."""

import time

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.login_dialogs import (
    LOGGED_OUT_NOTICE,
    LOGGED_OUT_TEXTS,
    LOGIN_QUESTION_OPEN,
    LOGIN_UNANSWERED,
    OTHER_DEVICE_LOGIN_TEXTS,
    OTHER_DEVICE_QUESTION,
    QUESTION_ANSWER_WAIT_SECONDS,
    WRONG_PASSWORD,
    ClosedQuestionWatch,
    LoginAnswerWatch,
    classify_login_dialog,
)
from pro_katalk.platform.windows import screen_elements, user_session

# The server round trip after Enter
LOGIN_RESULT_WAIT_SECONDS = 30.0
FOCUS_WAIT_SECONDS = 3.0
POLL_SECONDS = 0.2


def _is_true_within(condition, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while not condition():
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)
    return True


class WindowsLoginScreen:
    def __init__(self, desktop=None):
        if desktop is None:
            # Imported here so the checks can run on any OS with a fake desktop
            from pro_katalk.platform.windows.win32_room_desktop import Win32RoomDesktop

            desktop = Win32RoomDesktop()
        self._desktop = desktop
        self._is_login_submitted = False

    def _main_windows(self) -> list[int]:
        return [
            handle
            for handle in self._desktop.list_kakaotalk_windows()
            if self._desktop.window_title(handle) == screen_elements.MAIN_WINDOW_TITLE
        ]

    def _login_form(self) -> tuple[int, int, int] | None:
        """(window, login id field, password field) only when the window is certainly the login screen."""
        for handle in self._main_windows():
            if self._desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME:
                continue
            # The password field is hidden until it is clicked, so hidden fields count
            fields = self._desktop.list_child_controls(handle, screen_elements.LOGIN_EDIT_CLASS_NAME, visible_only=False)
            fields.sort(key=lambda field: self._desktop.is_password_control(field))
            if (
                len(fields) == 2
                and not self._desktop.is_password_control(fields[0])
                and self._desktop.is_password_control(fields[1])
            ):
                return handle, fields[0], fields[1]
        return None

    def is_app_running(self) -> bool:
        # Unused for now: Windows answers come from the app's screen, so there is no stale database
        return bool(self._desktop.list_kakaotalk_windows())

    def has_network_connection(self) -> bool | None:
        # Unused: Windows has no local copy to go stale and no waiting on one
        return None

    def is_app_responding(self, timeout_seconds: float) -> bool | None:
        # Unused: nothing on Windows waits on the app
        return None

    def is_screen_locked(self) -> bool:
        return user_session.is_screen_locked()

    def seconds_since_user_input(self) -> float:
        return user_session.seconds_since_user_input()

    def is_logged_out_notice_shown(self) -> bool:
        return LOGGED_OUT_NOTICE in self._dialog_kinds()

    def is_login_screen_shown(self) -> bool:
        return self._login_form() is not None

    def is_chat_list_shown(self) -> bool:
        return any(self._desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME for handle in self._main_windows())

    def _dialog_kinds(self) -> list[str]:
        """Login dialogs on screen, told by text: the app draws its buttons, so they cannot be counted."""
        return [
            kind
            for handle in self._desktop.list_kakaotalk_windows()
            if (kind := classify_login_dialog(self._desktop.window_texts(handle), None))
        ]

    def close_logged_out_notice(self) -> None:
        """Nothing is pressed here: without a button count the notice cannot be told apart for certain."""

    def is_wrong_password_shown(self) -> bool:
        return WRONG_PASSWORD in self._dialog_kinds()

    def _other_device_error(self) -> ProKaTalkError:
        return ProKaTalkError(
            "other_device_login_dialog",
            f"KakaoTalk asks whether to log out the other device and log in here; {self._describe_done()}",
            ["Ask the user: confirming in KakaoTalk logs the other device out. Do not press it for them"],
        )

    def raise_if_other_device_dialog_shown(self) -> None:
        kinds = self._dialog_kinds()
        if OTHER_DEVICE_QUESTION in kinds:
            raise self._other_device_error()
        if LOGGED_OUT_NOTICE in kinds:
            raise ProKaTalkError(
                "login_dialog_open",
                f"KakaoTalk says another device logged this one out; {self._describe_done()}",
                ["Ask the user to close that notice, then run pro-katalk login again"],
            )
        self._raise_if_unread_dialog_over_login()

    def _describe_done(self) -> str:
        return "the login was submitted and is waiting for the answer" if self._is_login_submitted else "nothing was done"

    def _raise_if_unread_dialog_over_login(self) -> None:
        """The app draws its dialogs, so the text above can be empty; an untitled window on the login screen is one."""
        if not self.is_login_screen_shown():
            return
        for handle in self._desktop.list_kakaotalk_windows():
            is_app_window = self._desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME
            if is_app_window and not self._desktop.window_title(handle):
                if self._is_other_device_question_drawn(handle):
                    raise self._other_device_error()
                summary = (
                    "The login was submitted and a KakaoTalk dialog is waiting"
                    if self._is_login_submitted
                    else "A KakaoTalk dialog is open over the login screen; nothing was typed"
                )
                raise ProKaTalkError(
                    "login_dialog_open",
                    summary,
                    ["Ask the user to read and answer it: it may log out another device. Do not press it for them"],
                )

    def _is_other_device_question_drawn(self, window_handle: int) -> bool:
        """Nothing is pressed either way; a misread as this question allows one more try of the same login."""
        # OCR puts spaces between Korean letters where it likes, so both sides are compared without any
        words = "".join(self._desktop.picture_text(window_handle).split())
        known_texts = [known.replace(" ", "") for known in OTHER_DEVICE_LOGIN_TEXTS]
        is_about_another_device = any(known in words for known in known_texts)
        return is_about_another_device and not any(known.replace(" ", "") in words for known in LOGGED_OUT_TEXTS)

    def _focus(self, window: int, field: int) -> None:
        self._desktop.focus_control(window, field)
        is_ready = lambda: self._desktop.foreground_window() == window and self._desktop.focused_control(window) == field  # noqa: E731
        if not _is_true_within(is_ready, FOCUS_WAIT_SECONDS):
            raise ProKaTalkError(
                "login_field_not_focused", "The login field did not get the keyboard; nothing was typed", ["Log in by hand"]
            )

    def _fill(self, window: int, field: int, text: str, is_secret: bool = False) -> None:
        if is_secret:
            self._desktop.click_control(window, field)
        self._focus(window, field)
        self._desktop.set_control_text(field, text)
        # A password field never gives its text away, so only its length can be compared
        entered = (
            self._desktop.control_text_length(field) == len(text) if is_secret else self._desktop.control_text(field) == text
        )
        if not entered:
            self._desktop.set_control_text(field, "")
            raise ProKaTalkError(
                "login_not_entered", "KakaoTalk did not accept the typed login; nothing was submitted", ["Log in by hand"]
            )

    def can_take_over(self) -> bool:
        # The dialog is drawn by the app and read by OCR: its buttons cannot be told for certain
        return False

    def cancel_other_device_question(self) -> None:
        """Never reached: nothing is pressed on Windows."""

    def clear_password_field(self) -> bool:
        form = self._login_form()
        if form is None:
            return False
        self._desktop.set_control_text(form[2], "")
        return True

    def _is_question_shown(self) -> bool:
        if OTHER_DEVICE_QUESTION in self._dialog_kinds():
            return True
        return any(
            self._desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME
            and not self._desktop.window_title(handle)
            and self._is_other_device_question_drawn(handle)
            for handle in self._desktop.list_kakaotalk_windows()
        )

    def _is_any_dialog_open(self) -> bool:
        """Told by the windows, not by reading them: a misread must not look like a cancelled question"""
        return OTHER_DEVICE_QUESTION in self._dialog_kinds() or any(
            self._desktop.window_class(handle) == screen_elements.WINDOW_CLASS_NAME
            and not self._desktop.window_title(handle)
            for handle in self._desktop.list_kakaotalk_windows()
        )

    def submit_login(self, email: str, password: str, is_take_over: bool = False) -> str:
        form = self._login_form()
        if form is None:
            raise ProKaTalkError(
                "login_form_not_found", "The login form looks different than expected", ["Log in by hand in KakaoTalk"]
            )
        window, email_field, password_field = form
        watch = LoginAnswerWatch(self.is_wrong_password_shown())
        answers: list[str] = []

        def is_answered() -> bool:
            # The main window keeps its title and class while the form is still there
            is_chat_list_shown = self.is_chat_list_shown() and not self.is_login_screen_shown()
            is_question_shown = not is_chat_list_shown and not watch.has_seen_question and self._is_question_shown()
            answer = watch.read(
                is_chat_list_shown, not is_chat_list_shown and self.is_wrong_password_shown(), is_question_shown)
            answers.extend([answer] if answer else [])
            return bool(answer)

        try:
            self._fill(window, email_field, email)
            self._fill(window, password_field, password, is_secret=True)
            # Checked again right before Enter: the key goes to whatever has the keyboard
            self._focus(window, password_field)
            # Typing may already have cleared an old message
            watch.read(False, self.is_wrong_password_shown())
            self._desktop.press_enter()
            self._is_login_submitted = True
            _is_true_within(lambda: is_answered() or watch.has_seen_question, LOGIN_RESULT_WAIT_SECONDS)
            if not watch.has_seen_question:
                return answers[0] if answers else LOGIN_UNANSWERED
            # The person answers the question; the typed password stays only this long, shorter after a cancel
            closed_question = ClosedQuestionWatch()
            _is_true_within(
                lambda: is_answered()
                or closed_question.is_cancelled(self.is_login_screen_shown() and not self._is_any_dialog_open()),
                QUESTION_ANSWER_WAIT_SECONDS)
            return answers[0] if answers else LOGIN_QUESTION_OPEN
        finally:
            # A typed password must not stay in the form, whatever happened
            still_there = self._login_form()
            if still_there is not None:
                self._desktop.set_control_text(still_there[2], "")
