"""Platform selection: the only place that maps the running OS to its implementation."""

import sys

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.platform.account_id_recovery_provider import AccountIdRecoveryProvider
from pro_katalk.platform.chat_database_provider import ChatDatabaseProvider
from pro_katalk.platform.chat_screen import ChatScreenProvider
from pro_katalk.platform.environment_probe import EnvironmentProbe
from pro_katalk.platform.login_screen import LoginScreen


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


def select_chat_database_provider() -> ChatDatabaseProvider:
    if sys.platform == "darwin":
        from pro_katalk.platform.macos.chat_database_provider import MacosChatDatabaseProvider

        return MacosChatDatabaseProvider()
    if sys.platform == "win32":
        from pro_katalk.platform.windows.chat_database_provider import WindowsChatDatabaseProvider

        return WindowsChatDatabaseProvider()
    raise ProKaTalkError(
        "unsupported_platform",
        f"KakaoTalk has no desktop app for {sys.platform}",
        ["Run this on macOS or Windows"],
    )


def select_account_id_recovery_provider() -> AccountIdRecoveryProvider:
    if sys.platform == "darwin":
        from pro_katalk.platform.macos.account_id_recovery import MacosAccountIdRecoveryProvider

        return MacosAccountIdRecoveryProvider()
    raise ProKaTalkError(
        "not_implemented_on_this_platform",
        "Account recovery is only built for macOS so far",
        ["Follow https://github.com/Cassiiopeia/ProKaTalk/issues/3"],
    )


def select_chat_screen_provider() -> ChatScreenProvider:
    if sys.platform == "darwin":
        from pro_katalk.platform.macos.chat_screen import MacosChatScreenProvider

        return MacosChatScreenProvider()
    raise ProKaTalkError(
        "not_implemented_on_this_platform",
        "Sending is only built for macOS so far",
        ["Follow https://github.com/Cassiiopeia/ProKaTalk/issues/3"],
    )


def select_login_screen() -> LoginScreen:
    if sys.platform == "darwin":
        from pro_katalk.platform.macos.login_screen import MacosLoginScreen

        return MacosLoginScreen()
    raise ProKaTalkError(
        "not_implemented_on_this_platform",
        "Login is only built for macOS so far",
        ["Follow https://github.com/Cassiiopeia/ProKaTalk/issues/3"],
    )
