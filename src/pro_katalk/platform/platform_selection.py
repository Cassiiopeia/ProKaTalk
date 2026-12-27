"""Platform selection: the only place that maps the running OS to its implementation."""

import sys
from importlib import import_module

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.platform_names import PLATFORM_MACOS, PLATFORM_WINDOWS
from pro_katalk.platform.account_id_recovery_provider import AccountIdRecoveryProvider
from pro_katalk.platform.chat_database_provider import ChatDatabaseProvider
from pro_katalk.platform.chat_row_watcher import ChatRowWatcher
from pro_katalk.platform.chat_screen import ChatScreenProvider
from pro_katalk.platform.environment_probe import EnvironmentProbe
from pro_katalk.platform.login_screen import LoginScreen
from pro_katalk.platform.room_archive import RoomArchiveProvider


def current_platform_name() -> str:
    if sys.platform == "darwin":
        return PLATFORM_MACOS
    if sys.platform == "win32":
        return PLATFORM_WINDOWS
    return sys.platform


def _create_adapter(module_name: str, class_names: dict[str, str], *arguments):
    """Load platform/<os>/<module> and create the class that OS has; imports stay lazy so one OS never loads another's."""
    platform_name = current_platform_name()
    if platform_name not in (PLATFORM_MACOS, PLATFORM_WINDOWS):
        raise ProKaTalkError(
            "unsupported_platform", f"KakaoTalk has no desktop app for {platform_name}", ["Run this on macOS or Windows"]
        )
    if platform_name not in class_names:
        raise ProKaTalkError(
            "not_implemented_on_this_platform",
            f"This is not built for {platform_name} yet",
            ["Follow https://github.com/Cassiiopeia/ProKaTalk/issues/210"],
        )
    module = import_module(f"pro_katalk.platform.{platform_name}.{module_name}")
    return getattr(module, class_names[platform_name])(*arguments)


def select_environment_probe() -> EnvironmentProbe:
    return _create_adapter(
        "environment_probe", {PLATFORM_MACOS: "MacosEnvironmentProbe", PLATFORM_WINDOWS: "WindowsEnvironmentProbe"}
    )


# Set for a run on made-up data (briefing --demo): every reader then gets that database
_replacement_chat_database_provider: ChatDatabaseProvider | None = None


def replace_chat_database_provider(provider: ChatDatabaseProvider | None) -> None:
    global _replacement_chat_database_provider
    _replacement_chat_database_provider = provider


def select_chat_database_provider() -> ChatDatabaseProvider:
    if _replacement_chat_database_provider is not None:
        return _replacement_chat_database_provider
    return _create_adapter(
        "chat_database_provider",
        {PLATFORM_MACOS: "MacosChatDatabaseProvider", PLATFORM_WINDOWS: "WindowsChatDatabaseProvider"},
    )


def select_account_id_recovery_provider() -> AccountIdRecoveryProvider:
    return _create_adapter(
        "account_id_recovery",
        {PLATFORM_MACOS: "MacosAccountIdRecoveryProvider", PLATFORM_WINDOWS: "WindowsAccountIdRecoveryProvider"},
    )


def select_chat_screen_provider() -> ChatScreenProvider:
    return _create_adapter(
        "chat_screen", {PLATFORM_MACOS: "MacosChatScreenProvider", PLATFORM_WINDOWS: "WindowsChatScreenProvider"}
    )


def select_room_archive_provider() -> RoomArchiveProvider:
    return _create_adapter("room_archive", {PLATFORM_WINDOWS: "WindowsRoomArchiveProvider"})


def select_chat_row_watcher(title: str) -> ChatRowWatcher:
    return _create_adapter("chat_list_row", {PLATFORM_WINDOWS: "WindowsChatRowWatcher"}, title)


def select_login_screen() -> LoginScreen:
    return _create_adapter("login_screen", {PLATFORM_MACOS: "MacosLoginScreen", PLATFORM_WINDOWS: "WindowsLoginScreen"})
