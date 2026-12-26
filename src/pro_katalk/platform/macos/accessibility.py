"""Thin helpers over the macOS Accessibility API: read, find and act on UI elements."""

import time

import HIServices  # ApplicationServices 전체(CoreText·Quartz)보다 가벼움

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.permission_request import build_permission_request
from pro_katalk.platform.macos.kakaotalk_locations import find_host_application_name

WAIT_STEP_SECONDS = 0.2
# Time a field needs after being focused before keys or text reach it
FOCUS_SETTLE_SECONDS = 0.3


def read_attribute(element, name: str):
    error, value = HIServices.AXUIElementCopyAttributeValue(element, name, None)
    return value if error == 0 else None


def set_attribute_error_code(element, name: str, value) -> int:
    """AXError of the write, 0 when done (-25202 invalid element, -25204 cannot complete)."""
    return HIServices.AXUIElementSetAttributeValue(element, name, value)


def write_attribute(element, name: str, value) -> bool:
    return set_attribute_error_code(element, name, value) == 0


def press(element) -> bool:
    return HIServices.AXUIElementPerformAction(element, "AXPress") == 0


def raise_window(window) -> None:
    HIServices.AXUIElementPerformAction(window, "AXRaise")


def application_element(process_identifier: int):
    return HIServices.AXUIElementCreateApplication(process_identifier)


def children_of(element, role: str | None = None) -> list:
    children = list(read_attribute(element, "AXChildren") or [])
    return children if role is None else [child for child in children if read_attribute(child, "AXRole") == role]


def find_child(element, role: str, identifier: str | None = None):
    for child in children_of(element, role):
        if identifier is None or read_attribute(child, "AXIdentifier") == identifier:
            return child
    return None


def frame_of(element) -> tuple[float, float, float, float] | None:
    """(x, y, width, height) on screen"""
    position, size = read_attribute(element, "AXPosition"), read_attribute(element, "AXSize")
    if position is None or size is None:
        return None
    point = HIServices.AXValueGetValue(position, HIServices.kAXValueCGPointType, None)[1]
    extent = HIServices.AXValueGetValue(size, HIServices.kAXValueCGSizeType, None)[1]
    return point.x, point.y, extent.width, extent.height


def is_value_settable(element) -> bool:
    error, is_settable = HIServices.AXUIElementIsAttributeSettable(element, "AXValue", None)
    return error == 0 and bool(is_settable)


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
    if HIServices.AXIsProcessTrusted():
        return
    application_name = find_host_application_name()
    raise ProKaTalkError(
        "accessibility_not_granted",
        "This app may not control KakaoTalk; nothing was done",
        [f"System Settings > Privacy & Security > Accessibility: turn on {application_name}"],
        {"permission_request": build_permission_request("Accessibility", application_name, is_restart_needed=False)},
    )
