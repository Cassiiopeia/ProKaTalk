"""The running KakaoTalk app: find its process and main window without taking the front."""

import subprocess

import AppKit

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.login_dialogs import LOGIN_DIALOG_TEXTS, OTHER_DEVICE_QUESTION, classify_login_dialog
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


def _walk(element, depth: int):
    """The element and everything under it, down to depth"""
    yield element
    if depth > 0:
        for child in children_of(element):
            yield from _walk(child, depth - 1)


def _text_of(element) -> str:
    text = read_attribute(element, "AXValue") or read_attribute(element, "AXTitle") or ""
    return text if isinstance(text, str) else ""


def find_login_dialogs(running_application) -> list[tuple[str, list]]:
    """(kind, buttons) of every login dialog in a KakaoTalk window or sheet (read only, nothing is pressed)"""
    application = application_element(running_application.processIdentifier())
    found = []
    for window in read_attribute(application, "AXWindows") or []:
        sheets = [e for e in _walk(window, DIALOG_SEARCH_DEPTH) if read_attribute(e, "AXRole") == "AXSheet"]
        # A sheet is the dialog by itself; without one the whole window is
        for container in sheets or [window]:
            elements = list(_walk(container, DIALOG_SEARCH_DEPTH))
            texts = [_text_of(e) for e in elements]
            if not any(known in text for text in texts for known in LOGIN_DIALOG_TEXTS):
                continue
            # Titled buttons only: the close and zoom controls of a window have no title
            buttons = [e for e in elements if read_attribute(e, "AXRole") == "AXButton" and read_attribute(e, "AXTitle")]
            kind = classify_login_dialog(texts, len(buttons))
            if kind:
                found.append((kind, buttons))
    return found


def is_other_device_dialog_shown(running_application) -> bool:
    """The question whether to log out the other device is on screen"""
    return any(kind == OTHER_DEVICE_QUESTION for kind, _ in find_login_dialogs(running_application))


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
