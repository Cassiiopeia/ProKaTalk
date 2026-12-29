"""Which windows this tool opened and left: a title cannot tell them from ones the user or a friend of the same
name has. The own chat, and rooms kept open for the assistant."""

import json

import objc
import Quartz

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.macos.accessibility import frame_of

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


def _kept_path(chat_id: int):
    return resolve_work_folder(RECORD_FEATURE_NAME) / f"kept_room_{chat_id}.json"


def remember_kept_window(running_application, window, chat_id: int, title: str) -> None:
    identity, frame = _identity(running_application, window), frame_of(window)
    if identity is None or frame is None:
        return
    path = _kept_path(chat_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=OWNER_ONLY_FILE_MODE, exist_ok=True)
    path.write_text(json.dumps({**identity, "frame": list(frame), "title": title}), encoding="utf-8")


def read_kept_window(chat_id: int) -> dict:
    try:
        record = json.loads(_kept_path(chat_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return record if isinstance(record, dict) else {}


def is_kept_window(running_application, window, record: dict) -> bool:
    """The very window this tool opened, still where it was left: moved or resized means the user took it over"""
    identity, frame = _identity(running_application, window), frame_of(window)
    if identity is None or frame is None or not record:
        return False
    return {**identity, "frame": list(frame)} == {key: record.get(key) for key in (*identity, "frame")}


def forget_kept_window(chat_id: int) -> None:
    _kept_path(chat_id).unlink(missing_ok=True)


def list_kept_chat_ids() -> list[int]:
    folder = resolve_work_folder(RECORD_FEATURE_NAME)
    return [int(path.stem.removeprefix("kept_room_")) for path in folder.glob("kept_room_*.json")]


def mark_kept_window_closed(chat_id: int, is_closed: bool = True) -> None:
    """The user closed it: this grant does not open one to keep again. The rest of the record stays, so a window
    that only went unseen for a moment is still known and closed later"""
    record = read_kept_window(chat_id)
    if record and bool(record.get("is_closed_by_user")) != is_closed:
        _kept_path(chat_id).write_text(json.dumps({**record, "is_closed_by_user": is_closed}), encoding="utf-8")


def find_recorded_window(record: dict, windows: list):
    """The window of the record by its id, whatever its title says now"""
    return next((window for window in windows if _window_number(window) == record.get("window_number")), None)


def is_surely_gone(running_application, record: dict) -> bool:
    """KakaoTalk started again, or the system lists no window of that id owned by it any more. A window missing from the app's
    own window list proves nothing: one on another desktop can be missing there"""
    launched = running_application.launchDate()
    if (launched is None or record.get("process_identifier") != running_application.processIdentifier()
            or record.get("launched_at") != launched.timeIntervalSince1970()):
        return launched is not None
    windows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID)
    ours = (record.get("window_number"), running_application.processIdentifier())
    return windows is not None and all(
        (window.get("kCGWindowNumber"), window.get("kCGWindowOwnerPID")) != ours for window in windows)

