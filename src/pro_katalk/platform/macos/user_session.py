"""The user's macOS session: is the screen locked, and how long since they touched the keyboard or mouse."""

import Quartz


def is_screen_locked() -> bool:
    session = Quartz.CGSessionCopyCurrentDictionary() or {}
    return bool(session.get("CGSSessionScreenIsLocked"))


def seconds_since_user_input() -> float:
    # HID state: real keys and mouse only, not the events this tool posts
    return Quartz.CGEventSourceSecondsSinceLastEventType(
        Quartz.kCGEventSourceStateHIDSystemState, Quartz.kCGAnyInputEventType)
