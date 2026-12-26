"""macOS environment probe: KakaoTalk install, data folder, database file, SQLCipher, Accessibility."""

import importlib
import re

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.permission_request import build_permission_request
from pro_katalk.core.platform_names import PLATFORM_MACOS
from pro_katalk.core.setting_registry import SETTINGS_BY_KEY
from pro_katalk.platform.environment_probe import EnvironmentCheck
from pro_katalk.platform.macos.kakaotalk_locations import (
    ACCESSIBILITY_SETTINGS_URL,
    DATABASE_FOLDER,
    FULL_DISK_ACCESS_SETTINGS_URL,
    KAKAOTALK_APP_PATH,
    KAKAOTALK_BUNDLE_IDENTIFIER,
    find_host_application_name,
    list_kakaotalk_folder,
)

# Database file name: 78 lowercase hex characters
DATABASE_FILE_NAME_PATTERN = re.compile(r"^[0-9a-f]{78}$")


class MacosEnvironmentProbe:
    platform_name = PLATFORM_MACOS
    hints = [
        "Reading chats needs the database file and sqlcipher3 only; KakaoTalk may be closed or logged out",
        "Sending and screen control also need the Accessibility permission",
        "The Accessibility permission belongs to the app that runs this command (terminal or agent app), not to pro-katalk",
    ]

    def run_checks(self) -> list[EnvironmentCheck]:
        return [
            self._check_app_installed(),
            self._check_database_file(),
            self._check_sqlcipher_module(),
            self._check_accessibility_permission(),
            self._check_app_running(),
            self._check_signed_in(),
            self._check_app_responding(),
            self._check_network_connection(),
        ]

    def _check_app_installed(self) -> EnvironmentCheck:
        is_installed = KAKAOTALK_APP_PATH.exists()
        return EnvironmentCheck(
            "app_installed",
            is_installed,
            str(KAKAOTALK_APP_PATH) if is_installed else "KakaoTalk.app not found",
            "" if is_installed else "Install KakaoTalk from the Mac App Store and log in once",
        )

    def _check_database_file(self) -> EnvironmentCheck:
        try:
            file_names = list_kakaotalk_folder(DATABASE_FOLDER)
        except ProKaTalkError as error:
            return EnvironmentCheck(
                "database_file", False, error.summary, error.next_steps[0],
                FULL_DISK_ACCESS_SETTINGS_URL, error.data.get("permission_request"),
            )
        database_file_count = sum(1 for name in file_names if DATABASE_FILE_NAME_PATTERN.match(name))
        return EnvironmentCheck(
            "database_file",
            database_file_count > 0,
            f"{database_file_count} database file(s) found",
            "" if database_file_count else "Open KakaoTalk, log in and open a chat so it creates its database",
        )

    def _check_sqlcipher_module(self) -> EnvironmentCheck:
        try:
            importlib.import_module("sqlcipher3")
        except ImportError:
            return EnvironmentCheck(
                "sqlcipher_module",
                False,
                "Python module sqlcipher3 is not importable",
                "brew install sqlcipher && pip install sqlcipher3",
            )
        return EnvironmentCheck("sqlcipher_module", True, "sqlcipher3 importable")

    def _check_accessibility_permission(self) -> EnvironmentCheck:
        try:
            application_services = importlib.import_module("HIServices")
        except ImportError:
            return EnvironmentCheck(
                "accessibility_permission",
                False,
                "pyobjc ApplicationServices is not importable",
                "pip install pyobjc-framework-ApplicationServices",
            )
        is_trusted = bool(application_services.AXIsProcessTrusted())
        return EnvironmentCheck(
            "accessibility_permission",
            is_trusted,
            "granted" if is_trusted else "not granted to the app running this command",
            "" if is_trusted else f"System Settings > Privacy & Security > Accessibility: turn on {find_host_application_name()}",
            "" if is_trusted else ACCESSIBILITY_SETTINGS_URL,
            None if is_trusted else build_permission_request(
                "Accessibility", find_host_application_name(), is_restart_needed=False
            ),
        )

    def _check_signed_in(self) -> EnvironmentCheck:
        try:
            login_screen = importlib.import_module("pro_katalk.platform.macos.login_screen")
            is_signed_in = login_screen.MacosLoginScreen().read_sign_in_state()
        except (ImportError, ProKaTalkError):
            is_signed_in = None
        detail = {True: "signed in", False: "signed out: reads return old messages only", None: "cannot tell"}
        return EnvironmentCheck(
            "signed_in",
            # Unknown (window closed, app locked or not running) is not a failure
            is_signed_in is not False,
            detail[is_signed_in],
            "Sign in to KakaoTalk (or run: pro-katalk login); until then 'latest' answers are stale"
            if is_signed_in is False
            else "",
            is_required=False,
        )

    def _check_app_responding(self) -> EnvironmentCheck:
        try:
            login_screen = importlib.import_module("pro_katalk.platform.macos.login_screen")
            seconds = SETTINGS_BY_KEY["receiving.response_seconds"].default
            is_responding = login_screen.MacosLoginScreen().is_app_responding(seconds)
        except (ImportError, ProKaTalkError):
            is_responding = None
        detail = {True: "answers", False: "does not answer: nothing new may be received", None: "cannot tell"}
        return EnvironmentCheck(
            "app_responding",
            is_responding is not False,
            detail[is_responding],
            "Ask the user whether to quit and reopen KakaoTalk (typed text may be lost), then run: pro-katalk login"
            if is_responding is False
            else "",
            is_required=False,
        )

    def _check_network_connection(self) -> EnvironmentCheck:
        try:
            login_screen = importlib.import_module("pro_katalk.platform.macos.login_screen")
            is_connected = login_screen.MacosLoginScreen().has_network_connection()
        except (ImportError, ProKaTalkError):
            is_connected = None
        detail = {True: "connected", False: "no connection: nothing new is received", None: "cannot tell"}
        return EnvironmentCheck(
            "network_connection",
            is_connected is not False,
            detail[is_connected],
            "Ask the user whether to quit and reopen KakaoTalk (typed text may be lost), then run: pro-katalk login"
            if is_connected is False
            else "",
            is_required=False,
        )

    def _check_app_running(self) -> EnvironmentCheck:
        try:
            app_kit = importlib.import_module("AppKit")
        except ImportError:
            return EnvironmentCheck("app_running", False, "AppKit is not importable", "pip install pyobjc-framework-Cocoa")
        running_applications = app_kit.NSWorkspace.sharedWorkspace().runningApplications()
        is_running = any(app.bundleIdentifier() == KAKAOTALK_BUNDLE_IDENTIFIER for app in running_applications)
        return EnvironmentCheck(
            "app_running",
            is_running,
            "running" if is_running else "not running",
            "" if is_running else "Open KakaoTalk (only needed for sending and screen control, not for reading)",
            is_required=False,
        )
