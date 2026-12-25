"""Windows account id recovery: nothing to recover, the id only serves the database reader that Windows lacks."""

from pathlib import Path

from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.windows.chat_database_provider import database_unavailable_error


class WindowsAccountIdRecoveryProvider:
    platform_name = PLATFORM_WINDOWS

    def recover_and_save_account_id(self) -> Path:
        raise database_unavailable_error()
