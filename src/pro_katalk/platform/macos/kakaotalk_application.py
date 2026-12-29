"""The running KakaoTalk app: find its process and main window without taking the front."""

import subprocess

import AppKit

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.login_dialogs import (
    LOGIN_DIALOG_TEXTS,
    OTHER_DEVICE_QUESTION,
    QUESTION_CONFIRM_TITLES,
    classify_login_dialog,
    is_take_over_question,
)
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import application_element, children_of, frame_of, read_attribute, wait_until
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


def _is_titled_button(element) -> bool:
    """The close and zoom controls of a window have no title"""
    return read_attribute(element, "AXRole") == "AXButton" and bool(read_attribute(element, "AXTitle"))


def _is_inside(element, window) -> bool:
    """Whether the element's middle lies in the window; True when either frame cannot be read"""
    frame, window_frame = frame_of(element), frame_of(window)
    if frame is None or window_frame is None:
        return True
    x, y, width, height = window_frame
    return x <= frame[0] + frame[2] / 2 <= x + width and y <= frame[1] + frame[3] / 2 <= y + height


def _dialog_groups(element, depth: int) -> list[list]:
    """For every dialog text under the element, the elements of the nearest group around it that has a button.

    Buttons of the login form behind a dialog are outside that group, so they are not counted.
    """
    if any(known in _text_of(element) for known in LOGIN_DIALOG_TEXTS):
        return [[element]]
    groups = []
    for child in children_of(element) if depth > 0 else []:
        groups.extend(_dialog_groups(child, depth - 1))
    if not any(len(group) == 1 for group in groups):
        return groups
    elements = list(_walk(element, depth))
    if not any(_is_titled_button(e) for e in elements):
        return groups
    # Texts still waiting for a button (a group of one) share this one
    return [group for group in groups if len(group) > 1] + [elements]


def find_login_dialogs(running_application) -> list[tuple[str, list]]:
    """(kind, buttons) of every login dialog in a KakaoTalk window or sheet (read only, nothing is pressed)"""
    application = application_element(running_application.processIdentifier())
    found = []
    for window in read_attribute(application, "AXWindows") or []:
        for elements in _dialog_groups(window, DIALOG_SEARCH_DEPTH):
            # A small dialog window can list the form behind it: its buttons lie outside the dialog
            buttons = [e for e in elements if _is_titled_button(e) and _is_inside(e, window)]
            kind = classify_login_dialog([_text_of(e) for e in elements], len(buttons))
            if kind:
                found.append((kind, buttons))
    return found


def find_take_over_buttons(running_application) -> tuple | None:
    """(confirm, cancel) of the other-device question, only when its text and both buttons are certain"""
    application = application_element(running_application.processIdentifier())
    for window in read_attribute(application, "AXWindows") or []:
        for elements in _dialog_groups(window, DIALOG_SEARCH_DEPTH):
            buttons = [e for e in elements if _is_titled_button(e) and _is_inside(e, window)]
            titles = [read_attribute(button, "AXTitle") for button in buttons]
            if is_take_over_question([_text_of(e) for e in elements], titles):
                is_first_confirm = titles[0] in QUESTION_CONFIRM_TITLES
                return (buttons[0], buttons[1]) if is_first_confirm else (buttons[1], buttons[0])
    return None


def is_other_device_dialog_shown(running_application) -> bool:
    """The question whether to log out the other device is on screen"""
    return any(kind == OTHER_DEVICE_QUESTION for kind, _ in find_login_dialogs(running_application))


def other_device_login_error() -> ProKaTalkError:
    """Confirming the question logs the other device out, so only the user decides"""
    return ProKaTalkError(
        "other_device_login_dialog",
        "KakaoTalk asks whether to log out the other device and log in here; nothing was done",
        ["Ask the user: confirming in KakaoTalk logs the other device out. Do not press it for them",
         "Only when the user says to log the other device out: pro-katalk login --take-over"],
    )


def nothing_sent_error(code: str, summary: str, data: dict | None = None) -> ProKaTalkError:
    return ProKaTalkError(
        code, f"{summary}; nothing was sent", ["Keep hands off the Mac and run the command again"],
        {**(data or {}), "is_nothing_pressed": True},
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
