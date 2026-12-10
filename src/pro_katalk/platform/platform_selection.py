"""Platform selection: the only place that maps the running OS to its implementation."""

import sys

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.platform.environment_probe import EnvironmentProbe


def current_platform_name() -> str:
    if sys.platform == "darwin":
        return PLATFORM_MACOS
    if sys.platform == "win32":
        return PLATFORM_WINDOWS
    return sys.platform


def select_environment_probe() -> EnvironmentProbe:
    # Imports stay inside the branches so a macOS-only module never loads on Windows
    if sys.platform == "darwin":
        from pro_katalk.platform.macos.environment_probe import MacosEnvironmentProbe

        return MacosEnvironmentProbe()
    if sys.platform == "win32":
        from pro_katalk.platform.windows.environment_probe import WindowsEnvironmentProbe

        return WindowsEnvironmentProbe()
    raise ProKaTalkError(
        "unsupported_platform",
        f"KakaoTalk has no desktop app for {sys.platform}",
        ["Run this on macOS or Windows"],
    )
