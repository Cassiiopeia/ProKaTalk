"""The running KakaoTalk app: find its process and main window without taking the front."""

import subprocess

import AppKit

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import application_element, children_of, read_attribute, wait_until
from pro_katalk.platform.macos.kakaotalk_locations import KAKAOTALK_BUNDLE_IDENTIFIER

WINDOW_WAIT_SECONDS = 5.0
DIALOG_SEARCH_DEPTH = 4


def running_kakaotalk():
    applications = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(KAKAOTALK_BUNDLE_IDENTIFIER)
    if not applications:
        raise ProKaTalkError("app_not_running", "KakaoTalk is not running", ["Open KakaoTalk, log in, then run again"])
    return applications[0]


def is_other_device_dialog_shown(running_application) -> bool:
    """Any KakaoTalk window or sheet that carries the other-device login question (read only, nothing is pressed)"""
    application = application_element(running_application.processIdentifier())

    def has_question(element, depth: int) -> bool:
        text = read_attribute(element, "AXValue") or read_attribute(element, "AXTitle") or ""
        if isinstance(text, str) and any(known in text for known in screen_elements.OTHER_DEVICE_LOGIN_TEXTS):
            return True
        return depth > 0 and any(has_question(child, depth - 1) for child in children_of(element))

    return any(has_question(window, DIALOG_SEARCH_DEPTH) for window in read_attribute(application, "AXWindows") or [])


def other_device_login_error() -> ProKaTalkError:
    """Confirming the question logs the other device out, so only the user decides"""
    return ProKaTalkError(
        "other_device_login_dialog",
        "KakaoTalk asks whether to log out the other device and log in here; nothing was done",
        ["Ask the user: confirming in KakaoTalk logs the other device out. Do not press it for them"],
    )


def find_shown_main_window(running_application):
    """The main window only if it is there now; nothing is reopened."""
    application = application_element(running_application.processIdentifier())
    windows = read_attribute(application, "AXWindows") or []
    return next((w for w in windows if read_attribute(w, "AXIdentifier") == screen_elements.MAIN_WINDOW), None)


def find_main_window(running_application):
    """The main window, reopened if it was closed; None when it does not appear."""

    # `open` brings back a closed main window as a Dock click does; -g keeps it in the background
    subprocess.run(["open", "-g", "-b", KAKAOTALK_BUNDLE_IDENTIFIER], check=False)
    return wait_until(lambda: find_shown_main_window(running_application), WINDOW_WAIT_SECONDS)
