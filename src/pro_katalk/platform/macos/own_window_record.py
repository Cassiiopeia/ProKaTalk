"""Which own-chat window this tool opened and left: a title cannot tell it from a friend's of the same name."""

import json

import objc

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder

RECORD_FEATURE_NAME = "window"
RECORD_FILE_NAME = "own_chat_window.json"
ACCESSIBILITY_FRAMEWORK_PATH = "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework"


def _window_number(window) -> int | None:
    """The system's window id of an Accessibility window (never reused while the app runs); None when unknown"""
    functions: dict = {}
    try:
        bundle = objc.loadBundle("HIServices", {}, bundle_path=ACCESSIBILITY_FRAMEWORK_PATH, scan_classes=False)
        objc.loadBundleFunctions(bundle, functions, [("_AXUIElementGetWindow", b"i^{__AXUIElement=}o^I")])
        error, window_number = functions["_AXUIElementGetWindow"](window, None)
    except (objc.error, ValueError, KeyError):
        return None
    return window_number if error == 0 and window_number else None


def _identity(running_application, window) -> dict | None:
    """Window id plus the app run it belongs to: a restarted KakaoTalk counts ids again"""
    window_number = _window_number(window)
    launched = running_application.launchDate()
    if window_number is None or launched is None:
        return None
    return {
        "process_identifier": running_application.processIdentifier(),
        "launched_at": launched.timeIntervalSince1970(),
        "window_number": window_number,
    }


def _record_path():
    return resolve_work_folder(RECORD_FEATURE_NAME) / RECORD_FILE_NAME


def remember_own_window(running_application, window) -> None:
    identity = _identity(running_application, window)
    if identity is None:
        return
    path = _record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=OWNER_ONLY_FILE_MODE, exist_ok=True)
    path.write_text(json.dumps(identity), encoding="ascii")


def is_own_window(running_application, window) -> bool:
    """True only for the very window recorded above; anything unreadable is False"""
    try:
        recorded = json.loads(_record_path().read_text(encoding="ascii"))
    except (OSError, ValueError):
        return False
    identity = _identity(running_application, window)
    return identity is not None and identity == recorded
