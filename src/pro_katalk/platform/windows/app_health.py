"""Whether the running app can receive at all: an app cut off or stuck shows an old, quiet list."""

import ctypes
import subprocess
import time
from ctypes import wintypes

import win32process

# Listing the connections costs a new process, so it is not asked at every look
CONNECTION_CHECK_SECONDS = 10.0
RESPONSE_MILLISECONDS = 3000
SEND_MESSAGE_ABORT_IF_HUNG = 0x0002
NULL_MESSAGE = 0


class AppHealth:
    def __init__(self):
        self.checked_at = None
        self.was_connected = True

    def problem(self, window_handle: int) -> str | None:
        """Why nothing may be arriving. A connection that is dead but still listed is not noticed"""
        answered = ctypes.windll.user32.SendMessageTimeoutW(
            window_handle, NULL_MESSAGE, 0, 0, SEND_MESSAGE_ABORT_IF_HUNG, RESPONSE_MILLISECONDS,
            ctypes.byref(wintypes.DWORD()),
        )
        if not answered:
            return "kakaotalk_not_responding"
        if not ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(wintypes.DWORD()), 0):
            return "computer_offline"
        now = time.monotonic()
        if self.checked_at is None or now - self.checked_at >= CONNECTION_CHECK_SECONDS:
            self.checked_at = now
            self.was_connected = _has_connection(win32process.GetWindowThreadProcessId(window_handle)[1])
        return None if self.was_connected else "kakaotalk_not_connected"


def _has_connection(process_id: int) -> bool:
    for protocol in ("TCP", "TCPv6"):
        listed = subprocess.run(
            ["netstat", "-ano", "-p", protocol], capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.decode("ascii", "replace")
        for line in listed.splitlines():
            fields = line.split()
            is_ours = len(fields) == 5 and fields[3] == "ESTABLISHED" and fields[4] == str(process_id)
            if is_ours and not fields[2].startswith(("127.", "[::1]")):
                return True
    return False
