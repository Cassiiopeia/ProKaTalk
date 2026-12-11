"""Where KakaoTalk for Mac lives, and whether macOS lets this process read it."""

import os
import re
import subprocess
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.permission_request import build_permission_request

KAKAOTALK_APP_PATH = Path("/Applications/KakaoTalk.app")
KAKAOTALK_BUNDLE_IDENTIFIER = "com.kakao.KakaoTalkMac"
KAKAOTALK_DATA_FOLDER = Path.home() / "Library/Containers" / KAKAOTALK_BUNDLE_IDENTIFIER / "Data/Library"
DATABASE_FOLDER = KAKAOTALK_DATA_FOLDER / "Application Support" / KAKAOTALK_BUNDLE_IDENTIFIER
PREFERENCES_FOLDER = KAKAOTALK_DATA_FOLDER / "Preferences"

# macOS privacy: another app's container needs Full Disk Access for the app that runs this command
FULL_DISK_ACCESS_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"
ACCESSIBILITY_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
APPLICATION_BUNDLE_PATTERN = re.compile(r"/([^/]+)\.app/Contents/")
UNKNOWN_HOST_APPLICATION = "your terminal or agent app"


def find_host_application_name() -> str:
    """The .app that started this process: macOS grants permissions to it, not to pro-katalk."""
    process_identifier = os.getpid()
    host_name = UNKNOWN_HOST_APPLICATION
    while process_identifier > 1:
        listing = subprocess.run(
            ["ps", "-o", "ppid=,comm=", "-p", str(process_identifier)], capture_output=True, text=True
        ).stdout.split(maxsplit=1)
        if len(listing) < 2:
            break
        match = APPLICATION_BUNDLE_PATTERN.search(listing[1])
        # The outermost app wins: helpers live inside the app the user sees in Settings
        if match:
            host_name = match.group(1)
        process_identifier = int(listing[0])
    return host_name


def full_disk_access_next_step() -> str:
    return (
        f"System Settings > Privacy & Security > Full Disk Access: turn on {find_host_application_name()}, "
        "then restart it (pro-katalk doctor --open-settings opens this screen)"
    )


def full_disk_access_request() -> dict:
    return build_permission_request("Full Disk Access", find_host_application_name(), is_restart_needed=True)


def list_kakaotalk_folder(folder: Path) -> list[str]:
    """File names in a KakaoTalk folder; empty when it does not exist, a guided error when macOS blocks it."""
    try:
        return os.listdir(folder)
    except FileNotFoundError:
        return []
    except PermissionError as error:
        raise ProKaTalkError(
            "kakaotalk_folder_blocked",
            "macOS does not let this app read the KakaoTalk folder",
            [full_disk_access_next_step()],
            {"permission_request": full_disk_access_request()},
        ) from error
