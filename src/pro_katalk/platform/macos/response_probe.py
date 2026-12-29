"""Whether an app still answers. One read of its own role: nothing is pressed, opened or brought to the front."""

import HIServices

# The app did not answer within the time given
CANNOT_COMPLETE = HIServices.kAXErrorCannotComplete
ATTEMPTS = 2


def is_app_answering(process_id: int, timeout_seconds: float) -> bool | None:
    """False when no attempt could be completed (timed out, or the app takes no read yet); None when it cannot tell"""
    if not HIServices.AXIsProcessTrusted():
        return None
    element = HIServices.AXUIElementCreateApplication(process_id)
    # Set on this element only, so other reads keep the system time limit
    HIServices.AXUIElementSetMessagingTimeout(element, timeout_seconds)
    for _ in range(ATTEMPTS):
        error, _value = HIServices.AXUIElementCopyAttributeValue(element, "AXRole", None)
        if error != CANNOT_COMPLETE:
            return True if error == 0 else None
    return False
