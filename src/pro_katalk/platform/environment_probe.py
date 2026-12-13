"""Environment probe: the port every OS implements to report what works on this computer."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class EnvironmentCheck:
    name: str  # stable key, for example "accessibility_permission"
    is_ok: bool
    detail: str  # never contains ids, keys or chat content
    next_step: str = ""  # what to do when is_ok is False
    settings_url: str = ""  # system settings screen that fixes it, when there is one
    permission_request: dict | None = None  # set when only the user can fix it with a permission switch
    is_required: bool = True  # False for a state the person can change at will, such as KakaoTalk being closed


class EnvironmentProbe(Protocol):
    platform_name: str
    hints: list[str]  # facts that hold only on this system

    def run_checks(self) -> list[EnvironmentCheck]: ...
