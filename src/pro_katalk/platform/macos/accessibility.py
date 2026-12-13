"""Thin helpers over the macOS Accessibility API: read, find and act on UI elements."""

import time

import ApplicationServices

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.permission_request import build_permission_request
from pro_katalk.platform.macos.kakaotalk_locations import find_host_application_name

WAIT_STEP_SECONDS = 0.2


def read_attribute(element, name: str):
    error, value = ApplicationServices.AXUIElementCopyAttributeValue(element, name, None)
    return value if error == 0 else None


def write_attribute(element, name: str, value) -> bool:
    return ApplicationServices.AXUIElementSetAttributeValue(element, name, value) == 0


def press(element) -> bool:
    return ApplicationServices.AXUIElementPerformAction(element, "AXPress") == 0


def raise_window(window) -> None:
    ApplicationServices.AXUIElementPerformAction(window, "AXRaise")


def application_element(process_identifier: int):
    return ApplicationServices.AXUIElementCreateApplication(process_identifier)


def children_of(element, role: str | None = None) -> list:
    children = list(read_attribute(element, "AXChildren") or [])
    return children if role is None else [child for child in children if read_attribute(child, "AXRole") == role]


def find_child(element, role: str, identifier: str | None = None):
    for child in children_of(element, role):
        if identifier is None or read_attribute(child, "AXIdentifier") == identifier:
            return child
    return None


def wait_until(find, timeout_seconds: float):
    """Poll until find() returns something truthy; None when the time runs out."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        found = find()
        if found or time.monotonic() >= deadline:
            return found or None
        time.sleep(WAIT_STEP_SECONDS)


def ensure_accessibility_permission() -> None:
    """Without it the windows read as empty, which would look like being logged out."""
    if ApplicationServices.AXIsProcessTrusted():
        return
    application_name = find_host_application_name()
    raise ProKaTalkError(
        "accessibility_not_granted",
        "This app may not control KakaoTalk; nothing was done",
        [f"System Settings > Privacy & Security > Accessibility: turn on {application_name}"],
        {"permission_request": build_permission_request("Accessibility", application_name, is_restart_needed=False)},
    )
