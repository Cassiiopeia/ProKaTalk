"""Dialogs a login meets: which one it is, told by its text and its number of buttons."""

from pro_katalk.core.errors import ProKaTalkError

# "Logged in on another device: log it out and log in here?" (cancel and confirm)
OTHER_DEVICE_QUESTION = "other_device_question"
# "You were logged out because another device logged in" (one button, only says so)
LOGGED_OUT_NOTICE = "logged_out_notice"
# "Check the Kakao account or password" (one button)
WRONG_PASSWORD = "wrong_password"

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
    if any(known in joined for known in WRONG_PASSWORD_TEXTS):
        return WRONG_PASSWORD
    if not any(known in joined for known in OTHER_DEVICE_LOGIN_TEXTS):
        return None
    if any(known in joined for known in LOGGED_OUT_TEXTS) and button_count in (1, None):
        return LOGGED_OUT_NOTICE
    return OTHER_DEVICE_QUESTION


def wrong_password_error() -> ProKaTalkError:
    """Trying a rejected password again can lock the account, so only the user goes on"""
    return ProKaTalkError(
        "login_wrong_password",
        "KakaoTalk rejected the account or password; no further attempt is made",
        ["Ask the user to check it and save it again: pro-katalk auth set. Do not retry: the account can be locked"],
    )
