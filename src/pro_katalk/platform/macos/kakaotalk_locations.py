"""Where KakaoTalk for Mac lives, and whether macOS lets this process read it."""

import os
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError

KAKAOTALK_APP_PATH = Path("/Applications/KakaoTalk.app")
KAKAOTALK_BUNDLE_IDENTIFIER = "com.kakao.KakaoTalkMac"
KAKAOTALK_DATA_FOLDER = Path.home() / "Library/Containers" / KAKAOTALK_BUNDLE_IDENTIFIER / "Data/Library"
DATABASE_FOLDER = KAKAOTALK_DATA_FOLDER / "Application Support" / KAKAOTALK_BUNDLE_IDENTIFIER
PREFERENCES_FOLDER = KAKAOTALK_DATA_FOLDER / "Preferences"

# macOS privacy: another app's container needs Full Disk Access for the app that runs this command
FULL_DISK_ACCESS_NEXT_STEP = (
    "System Settings > Privacy & Security > Full Disk Access: allow your terminal or agent app, then restart it"
)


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
            [FULL_DISK_ACCESS_NEXT_STEP],
        ) from error
