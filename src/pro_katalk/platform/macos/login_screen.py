"""macOS login screen: fill the saved login into the app's own fields, without keystrokes."""

import subprocess
import time

import HIServices  # ApplicationServices 전체(CoreText·Quartz)보다 가벼움

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.login_dialogs import (
    LOGGED_OUT_NOTICE,
    LOGIN_QUESTION_OPEN,
    LOGIN_UNANSWERED,
    NOTICE_BUTTON_TITLES,
    QUESTION_ANSWER_WAIT_SECONDS,
    WRONG_PASSWORD,
    ClosedQuestionWatch,
    LoginAnswerWatch,
)
from pro_katalk.platform.macos import screen_elements, user_session
from pro_katalk.platform.macos.accessibility import (
    FOCUS_SETTLE_SECONDS,
    children_of,
    find_child,
    press,
    read_attribute,
    wait_until,
    write_attribute,
)
from pro_katalk.platform.macos.kakaotalk_application import (
    find_login_dialogs,
    find_main_window,
    find_shown_main_window,
    find_take_over_buttons,
    is_other_device_dialog_shown,
    other_device_login_error,
    running_kakaotalk,
)
from pro_katalk.platform.macos.keyboard_and_clipboard import brought_to_front, type_text
from pro_katalk.platform.macos.network_probe import has_established_connection
from pro_katalk.platform.macos.response_probe import is_app_answering

# The server round trip after pressing the button
LOGIN_RESULT_WAIT_SECONDS = 30.0
# The buttons of the other-device question can appear a little after its text
TAKE_OVER_BUTTON_WAIT_SECONDS = 5.0
# The login form coming up after the logged-out notice is closed
NOTICE_CLOSE_WAIT_SECONDS = 5.0
# Time a typed login field needs before the next one
TYPED_FIELD_SETTLE_SECONDS = 0.5
FIELD_SEARCH_DEPTH = 4


def _descendants(element, role: str, depth: int = FIELD_SEARCH_DEPTH) -> list:
    found = []
    for child in children_of(element):
        if read_attribute(child, "AXRole") == role:
            found.append(child)
        elif depth > 0:
            found.extend(_descendants(child, role, depth - 1))
    return found


class MacosLoginScreen:
    def _main_window(self):
        return find_main_window(running_kakaotalk())

    def is_app_running(self) -> bool:
        try:
            running_kakaotalk()
        except ProKaTalkError:
            # A long-running command has seen the workspace list come back empty with the app running:
            # ask the process table before calling it closed
            return subprocess.run(["pgrep", "-x", "KakaoTalk"], capture_output=True).returncode == 0
        return True

    def has_network_connection(self) -> bool | None:
        try:
            process_id = running_kakaotalk().processIdentifier()
        except ProKaTalkError:
            return None
        return has_established_connection(process_id)

    def is_app_responding(self, timeout_seconds: float) -> bool | None:
        try:
            process_id = running_kakaotalk().processIdentifier()
        except ProKaTalkError:
            return None
        return is_app_answering(process_id, timeout_seconds)

    def read_sign_in_state(self) -> bool | None:
        # Without the permission the windows read as empty, so nothing can be told
        if not HIServices.AXIsProcessTrusted():
            return None
        window = find_shown_main_window(running_kakaotalk())
        if window is None:
            return None
        if self._is_chat_list_in(window):
            return True
        return False if self._is_login_form_in(window) else None

    def _is_chat_list_in(self, window) -> bool:
        return find_child(window, "AXButton", screen_elements.CHATS_TAB) is not None

    def _is_login_form_in(self, window) -> bool:
        title = (read_attribute(window, "AXTitle") or "").lower()
        has_logo = any(read_attribute(c, "AXIdentifier") == screen_elements.LOGIN_LOGO for c in children_of(window))
        return has_logo or any(text in title for text in screen_elements.LOGIN_WINDOW_TITLES)

    def is_screen_locked(self) -> bool:
        return user_session.is_screen_locked()

    def seconds_since_user_input(self) -> float:
        return user_session.seconds_since_user_input()

    def is_logged_out_notice_shown(self) -> bool:
        return any(kind == LOGGED_OUT_NOTICE for kind, _ in find_login_dialogs(running_kakaotalk()))

    def is_login_screen_shown(self) -> bool:
        window = self._main_window()
        return window is not None and not self._is_chat_list_in(window) and self._is_login_form_in(window)

    def is_chat_list_shown(self) -> bool:
        window = self._main_window()
        return window is not None and self._is_chat_list_in(window)

    def close_logged_out_notice(self) -> None:
        for kind, buttons in find_login_dialogs(running_kakaotalk()):
            if kind == LOGGED_OUT_NOTICE and len(buttons) == 1 and read_attribute(buttons[0], "AXTitle") in NOTICE_BUTTON_TITLES:
                press(buttons[0])
                wait_until(self.is_login_screen_shown, NOTICE_CLOSE_WAIT_SECONDS)

    def is_wrong_password_shown(self) -> bool:
        return any(kind == WRONG_PASSWORD for kind, _ in find_login_dialogs(running_kakaotalk()))

    def raise_if_other_device_dialog_shown(self) -> None:
        if is_other_device_dialog_shown(running_kakaotalk()):
            raise other_device_login_error()

    def can_take_over(self) -> bool:
        return True

    def cancel_other_device_question(self) -> None:
        buttons = find_take_over_buttons(running_kakaotalk())
        if buttons:
            press(buttons[1])
            wait_until(lambda: not is_other_device_dialog_shown(running_kakaotalk()), NOTICE_CLOSE_WAIT_SECONDS)

    def clear_password_field(self) -> bool:
        if not self.is_login_form_still_shown():
            return False
        fields = _descendants(self._main_window(), "AXSecureTextField")[:1]
        for field in fields:
            write_attribute(field, "AXValue", "")
        return bool(fields)

    def submit_login(self, email: str, password: str, is_take_over: bool = False) -> str:
        window = self._main_window()
        fields = _descendants(window, "AXTextField")
        secure_fields = _descendants(window, "AXSecureTextField")
        password_field = secure_fields[0] if secure_fields else (fields[1] if len(fields) > 1 else None)
        buttons = [
            button
            for button in _descendants(window, "AXButton")
            if read_attribute(button, "AXTitle") in screen_elements.LOGIN_BUTTON_TITLES
        ]
        if not fields or password_field is None or not buttons:
            raise ProKaTalkError(
                "login_form_not_found", "The login form looks different than expected", ["Log in by hand in KakaoTalk"]
            )
        running = running_kakaotalk()
        try:
            watch = self._type_and_press(running, fields[0], email, password_field, password, buttons[0])
            return self._wait_for_outcome(watch, is_take_over)
        finally:
            # A typed password must not stay in the form, whatever happened
            if self.is_login_form_still_shown():
                write_attribute(password_field, "AXValue", "")

    def is_login_form_still_shown(self) -> bool:
        window = find_shown_main_window(running_kakaotalk())
        return window is not None and not self._is_chat_list_in(window) and self._is_login_form_in(window)

    def _type_and_press(self, running, email_field, email: str, password_field, password: str, button) -> LoginAnswerWatch:
        watch = LoginAnswerWatch(self.is_wrong_password_shown())
        with brought_to_front(running):
            for field, text in ((email_field, email), (password_field, password)):
                write_attribute(field, "AXValue", "")
                write_attribute(field, "AXFocused", True)
                time.sleep(FOCUS_SETTLE_SECONDS)
                # Without the focus the password would be typed into the visible email field
                if not read_attribute(field, "AXFocused"):
                    for typed_field in (email_field, password_field):
                        write_attribute(typed_field, "AXValue", "")
                    raise ProKaTalkError("login_field_not_focused", "The login field did not take the focus", ["Log in by hand"])
                type_text(running.processIdentifier(), text)
            time.sleep(TYPED_FIELD_SETTLE_SECONDS)
            if not read_attribute(button, "AXEnabled"):
                raise ProKaTalkError("login_button_disabled", "KakaoTalk did not accept the typed login", ["Log in by hand"])
            # Typing may already have cleared an old message
            watch.read(False, self.is_wrong_password_shown())
            press(button)
        return watch

    def _wait_for_outcome(self, watch: LoginAnswerWatch, is_take_over: bool) -> str:
        """Server answer > at the other-device question: confirm (take over) or leave it to the person"""

        def read_answer():
            current = self._main_window()
            is_chat_list_shown = current is not None and self._is_chat_list_in(current)
            is_question_shown = not is_chat_list_shown and is_other_device_dialog_shown(running_kakaotalk())
            return watch.read(
                is_chat_list_shown, not is_chat_list_shown and self.is_wrong_password_shown(), is_question_shown)

        answer = wait_until(lambda: read_answer() or watch.has_seen_question, LOGIN_RESULT_WAIT_SECONDS)
        if not watch.has_seen_question:
            return answer or LOGIN_UNANSWERED
        if is_take_over:
            buttons = wait_until(lambda: find_take_over_buttons(running_kakaotalk()), TAKE_OVER_BUTTON_WAIT_SECONDS)
            # Not certainly the question: nothing is pressed and the password does not stay
            if not buttons:
                return LOGIN_QUESTION_OPEN
            press(buttons[0])
            return wait_until(read_answer, QUESTION_ANSWER_WAIT_SECONDS) or LOGIN_QUESTION_OPEN
        closed_question = ClosedQuestionWatch()

        def read_answer_of_the_person():
            answer = read_answer()
            if answer:
                return answer
            is_bare_login_form = self.is_login_form_still_shown() and not is_other_device_dialog_shown(running_kakaotalk())
            return LOGIN_QUESTION_OPEN if closed_question.is_cancelled(is_bare_login_form) else None

        return wait_until(read_answer_of_the_person, QUESTION_ANSWER_WAIT_SECONDS) or LOGIN_QUESTION_OPEN
