"""Pictures of one KakaoTalk window only: by window id, so nothing else on screen gets into them."""

import subprocess
import time
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.permission_request import build_permission_request
from pro_katalk.platform.macos.accessibility import read_attribute, write_attribute
from pro_katalk.platform.macos.kakaotalk_locations import find_host_application_name

SCREEN_RECORDING_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
# Time for older messages to load after a page up
SCROLL_SETTLE_SECONDS = 1.0


def _ensure_screen_recording_permission() -> None:
    import Quartz  # 캡처 때만 로드

    if Quartz.CGPreflightScreenCaptureAccess():
        return
    application_name = find_host_application_name()
    raise ProKaTalkError(
        "screen_recording_not_granted",
        "This app may not take pictures of windows; nothing was captured",
        [
            f"System Settings > Privacy & Security > Screen & System Audio Recording: turn on {application_name}, then reopen it",
            f'open "{SCREEN_RECORDING_SETTINGS_URL}"',
        ],
        {"permission_request": build_permission_request("Screen Recording", application_name, is_restart_needed=True)},
    )


def _find_window_id(process_identifier: int, title: str) -> int:
    import Quartz  # 캡처 때만 로드

    windows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID)
    window_ids = [
        window["kCGWindowNumber"]
        for window in windows
        if window.get("kCGWindowOwnerPID") == process_identifier
        and window.get("kCGWindowLayer") == 0
        and window.get("kCGWindowName") == title
    ]
    if len(window_ids) != 1:
        raise ProKaTalkError(
            "room_window_not_found", "No single window of this room to capture; nothing was captured", ["Run again"]
        )
    return window_ids[0]


def capture_window_pages(process_identifier: int, title: str, history_area, pages: int, folder: Path) -> list[Path]:
    """Newest screen first, one page up for each further picture; the history is scrolled back to the end"""
    import HIServices

    _ensure_screen_recording_permission()
    window_id = _find_window_id(process_identifier, title)
    scroll_bar = read_attribute(history_area, "AXVerticalScrollBar") if history_area else None
    paths = []
    try:
        for page in range(pages):
            if page:
                HIServices.AXUIElementPerformAction(history_area, "AXScrollUpByPage")
                time.sleep(SCROLL_SETTLE_SECONDS)
            path = folder / f"view-{time.time_ns()}-{page + 1}.png"
            # -o: no window shadow, -x: no sound, -l: this window even when covered
            subprocess.run(["screencapture", "-x", "-o", f"-l{window_id}", str(path)], check=False)
            if not path.is_file():
                raise ProKaTalkError("room_not_captured", "The window picture was not written", ["Run again"])
            path.chmod(OWNER_ONLY_FILE_MODE)
            paths.append(path)
    finally:
        if pages > 1 and scroll_bar is not None:
            write_attribute(scroll_bar, "AXValue", 1.0)
    return paths
