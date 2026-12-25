"""Dialogs a login meets: which one it is, told by its text and its number of buttons."""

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
# The only titles the notice button is pressed under
NOTICE_BUTTON_TITLES = ("확인", "OK")

# Texts of Login_Modal_Kickout_Title in the app's own ko/en/ja string resources; the notice carries the Korean one too
OTHER_DEVICE_LOGIN_TEXTS = ("다른 기기에서 로그인", "logged in on another device", "他のPCでログイン中")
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


class LoginAnswerWatch:
    """Screen readings around one submit > its outcome.

    The wrong-password text stays in the login form after a try, so a text that was already there counts
    as this try's answer only after it has been seen gone.
    """

    def __init__(self, was_wrong_password_shown: bool):
        self._is_message_stale = was_wrong_password_shown

    def read(self, is_chat_list_shown: bool, is_wrong_password_shown: bool) -> str | None:
        if is_chat_list_shown:
            return LOGIN_SUCCEEDED
        if not is_wrong_password_shown:
            self._is_message_stale = False
            return None
        return None if self._is_message_stale else LOGIN_REJECTED


def wrong_password_error() -> ProKaTalkError:
    """Trying a rejected password again can lock the account, so only the user goes on"""
    return ProKaTalkError(
        "login_wrong_password",
        "KakaoTalk rejected the account or password; no further attempt is made",
        ["Ask the user to check it and save it again: pro-katalk auth set. Do not retry: the account can be locked"],
    )
