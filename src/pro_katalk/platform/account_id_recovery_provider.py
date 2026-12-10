"""Port: finds the Kakao user id on this computer and saves it for later chat reading."""

from pathlib import Path
from typing import Protocol


class AccountIdRecoveryProvider(Protocol):
    platform_name: str

    def recover_and_save_account_id(self) -> Path: ...
