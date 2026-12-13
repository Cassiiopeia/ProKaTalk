"""Windows environment probe: KakaoTalk install, running process, data folder candidates, UI Automation."""

import importlib
import os
import subprocess
from pathlib import Path

from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.environment_probe import EnvironmentCheck

KAKAOTALK_PROCESS_NAME = "KakaoTalk.exe"


def _kakaotalk_install_candidates() -> list[Path]:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    program_files = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
    return [
        program_files / "Kakao/KakaoTalk/KakaoTalk.exe",
        local_app_data / "Kakao/KakaoTalk/KakaoTalk.exe",
    ]


def _kakaotalk_data_candidates() -> list[Path]:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    return [local_app_data / "Kakao/KakaoTalk", Path.home() / "AppData/Roaming/Kakao"]


class WindowsEnvironmentProbe:
    platform_name = PLATFORM_WINDOWS
    hints = [
        "The data folder check lists candidate folders only; where Windows KakaoTalk keeps chats is not verified yet",
    ]

    def run_checks(self) -> list[EnvironmentCheck]:
        return [
            self._check_app_installed(),
            self._check_data_folder(),
            self._check_ui_automation_module(),
            self._check_app_running(),
        ]

    def _check_app_installed(self) -> EnvironmentCheck:
        found_paths = [path for path in _kakaotalk_install_candidates() if path.exists()]
        return EnvironmentCheck(
            "app_installed",
            bool(found_paths),
            str(found_paths[0]) if found_paths else "KakaoTalk.exe not found in the known install folders",
            "" if found_paths else "Install KakaoTalk for Windows and log in once",
        )

    def _check_data_folder(self) -> EnvironmentCheck:
        # Read only: lists which candidate folders exist, never their contents
        found_folders = [path for path in _kakaotalk_data_candidates() if path.exists()]
        return EnvironmentCheck(
            "data_folder",
            bool(found_folders),
            f"{len(found_folders)} of {len(_kakaotalk_data_candidates())} candidate folders exist",
            "" if found_folders else "Open KakaoTalk, log in and open a chat so it creates its data",
        )

    def _check_ui_automation_module(self) -> EnvironmentCheck:
        try:
            importlib.import_module("pywinauto")
        except ImportError:
            return EnvironmentCheck(
                "ui_automation_module", False, "pywinauto is not importable", "pip install pywinauto"
            )
        return EnvironmentCheck("ui_automation_module", True, "pywinauto importable")

    def _check_app_running(self) -> EnvironmentCheck:
        completed = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {KAKAOTALK_PROCESS_NAME}"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        is_running = KAKAOTALK_PROCESS_NAME.lower() in (completed.stdout or "").lower()
        return EnvironmentCheck(
            "app_running",
            is_running,
            "running" if is_running else "not running",
            "" if is_running else "Open KakaoTalk (only needed for sending and screen control)",
            is_required=False,
        )
