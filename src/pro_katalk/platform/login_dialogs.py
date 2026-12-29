"""Dialogs a login meets: which one it is, told by its text and its number of buttons."""

import time

from pro_katalk.core.errors import ProKaTalkError

# "Logged in on another device: log it out and log in here?" (cancel and confirm)
OTHER_DEVICE_QUESTION = "other_device_question"
# "You were logged out because another device logged in" (one button, only says so)
LOGGED_OUT_NOTICE = "logged_out_notice"
# "Check the Kakao account or password" (one button)
WRONG_PASSWORD = "wrong_password"

# What one submitted login came to
LOGIN_SUCCEEDED = "succeeded"
LOGIN_REJECTED = "rejected"
LOGIN_UNANSWERED = "unanswered"
# The other-device question came up and the chat list was not reached afterwards
LOGIN_QUESTION_OPEN = "question_open"
# The wrong-password text came up after the question: what was rejected is not certain
LOGIN_REJECTED_AFTER_QUESTION = "rejected_after_question"
# How long the person has to answer the other-device question before the typed password is removed
QUESTION_ANSWER_WAIT_SECONDS = 60.0
# Question gone and only the login form left this long: it was cancelled. A confirmed login had its chat list
# within about 4 seconds, with the question still up for most of them
QUESTION_CLOSED_GRACE_SECONDS = 8.0
# The only titles the notice button is pressed under
NOTICE_BUTTON_TITLES = ("확인", "OK")

# Texts of Login_Modal_Kickout_Title in the app's own ko/en/ja string resources; the notice carries the Korean one too
OTHER_DEVICE_LOGIN_TEXTS = ("다른 기기에서 로그인", "logged in on another device", "他のPCでログイン中")
# The confirm button is pressed (--take-over) only when the question also says this; seen in Korean only
TAKE_OVER_QUESTION_TEXTS = ("강제 로그아웃하고",)
# Its two buttons
QUESTION_CONFIRM_TITLES = ("확인", "OK")
QUESTION_CANCEL_TITLES = ("취소", "Cancel")
# What only the notice says; both texts below were seen in Korean only
LOGGED_OUT_TEXTS = ("로그아웃 되었", "로그아웃되었")
WRONG_PASSWORD_TEXTS = ("카카오계정 또는 비밀번호를 다시 확인",)
LOGIN_DIALOG_TEXTS = OTHER_DEVICE_LOGIN_TEXTS + WRONG_PASSWORD_TEXTS


def classify_login_dialog(texts: list[str], button_count: int | None) -> str | None:
    """Dialog texts and buttons > which dialog, None for any other. button_count None: the OS cannot count them.

    Anything that asks about another device and is not certainly the notice counts as the question, which is never pressed.
    """
    joined = " ".join(texts)
    # The other-device dialogs come first: they can lie over a login form that still shows the wrong-password text
    if not any(known in joined for known in OTHER_DEVICE_LOGIN_TEXTS):
        return WRONG_PASSWORD if any(known in joined for known in WRONG_PASSWORD_TEXTS) else None
    if any(known in joined for known in LOGGED_OUT_TEXTS) and button_count in (1, None):
        return LOGGED_OUT_NOTICE
    return OTHER_DEVICE_QUESTION


def is_take_over_question(texts: list[str], button_titles: list[str]) -> bool:
    """True only for the exact question with one confirm and one cancel button: the only dialog ever confirmed"""
    joined = " ".join(texts)
    if not any(known in joined for known in TAKE_OVER_QUESTION_TEXTS) or len(button_titles) != 2:
        return False
    return (sum(title in QUESTION_CONFIRM_TITLES for title in button_titles) == 1
            and sum(title in QUESTION_CANCEL_TITLES for title in button_titles) == 1)


class ClosedQuestionWatch:
    """Readings after the question > True once the bare login form has stayed for the whole grace time"""

    def __init__(self):
        self._closed_since: float | None = None

    def is_cancelled(self, is_bare_login_form: bool) -> bool:
        if not is_bare_login_form:
            self._closed_since = None
            return False
        if self._closed_since is None:
            self._closed_since = time.monotonic()
        return time.monotonic() - self._closed_since >= QUESTION_CLOSED_GRACE_SECONDS


class LoginAnswerWatch:
    """Screen readings around one submit > its outcome.
    A wrong-password text left from an earlier try counts only after it has been seen gone."""

    def __init__(self, has_earlier_wrong_password: bool):
        self._is_message_stale = has_earlier_wrong_password
        self.has_seen_question = False

    def read(self, is_chat_list_shown: bool, is_wrong_password_shown: bool, is_question_shown: bool = False) -> str | None:
        if is_chat_list_shown:
            return LOGIN_SUCCEEDED
        self.has_seen_question = self.has_seen_question or is_question_shown
        if not is_wrong_password_shown:
            self._is_message_stale = False
            return None
        if self._is_message_stale or is_question_shown:
            return None
        return LOGIN_REJECTED_AFTER_QUESTION if self.has_seen_question else LOGIN_REJECTED


def unfinished_question_error(can_take_over: bool) -> ProKaTalkError:
    """Only when no rejection was seen: the answer about the other device is missing"""
    if can_take_over:
        answer_steps = [
            "If the question is still open, the user cancels it",
            "Only when the user says to log the other device out: pro-katalk login --take-over",
        ]
    else:
        answer_steps = ["If the question is still open, the user answers it in KakaoTalk: confirming logs the other device out"]
    return ProKaTalkError(
        "other_device_login_dialog",
        "KakaoTalk asked whether to log out the other device and the login was not finished; "
        "the typed password was removed from the form; no rejection of it was seen",
        ["Do not say the password is wrong", *answer_steps],
    )


def rejected_after_question_error() -> ProKaTalkError:
    """No further try is offered: the hourly limit applies and the account is not marked"""
    return ProKaTalkError(
        "login_rejected_after_question",
        "KakaoTalk rejected the login after the question about the other device; no further attempt is made",
        ["Do not retry. Tell the user to check the KakaoTalk window; whether the password is wrong is not certain"],
    )


def wrong_password_error() -> ProKaTalkError:
    """Trying a rejected password again can lock the account, so only the user goes on"""
    return ProKaTalkError(
        "login_wrong_password",
        "KakaoTalk rejected the account or password; no further attempt is made",
        ["Ask the user to check it and save it again: pro-katalk auth set. Do not retry: the account can be locked"],
    )
