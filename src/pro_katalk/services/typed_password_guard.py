"""A typed password must not stay in the login form, also when the command is stopped in the middle."""

import signal
import threading
from contextlib import contextmanager

from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.pro_katalk_paths import resolve_work_folder
from pro_katalk.platform.login_screen import LoginScreen

# Removed after a submit that ended normally; left after a failure or a kill, so the next run empties the field
MARKER_FILE_NAME = "password_in_form"
# Turned into an exit, so the cleanup of the running command still happens (SIGHUP is not on Windows)
STOP_SIGNAL_NAMES = ("SIGTERM", "SIGHUP")


def _marker_path():
    return resolve_work_folder("login") / MARKER_FILE_NAME


def clear_left_password(screen: LoginScreen) -> None:
    """A killed earlier run could not empty the field: done before anything else.
    The marker stays until the field was emptied, or the chat list shows there is no form any more"""
    if _marker_path().exists() and (screen.clear_password_field() or screen.is_chat_list_shown()):
        _marker_path().unlink(missing_ok=True)


def _exit_on_signal(signal_number, frame):
    raise SystemExit(128 + signal_number)


@contextmanager
def guarded_password_entry():
    """Around one submit: stop signals unwind normally, and a marker stays if the process dies anyway"""
    _marker_path().parent.mkdir(parents=True, exist_ok=True)
    _marker_path().touch(mode=OWNER_ONLY_FILE_MODE)
    previous_handlers = {}
    if threading.current_thread() is threading.main_thread():
        for signal_name in STOP_SIGNAL_NAMES:
            if hasattr(signal, signal_name):
                number = getattr(signal, signal_name)
                previous_handlers[number] = signal.signal(number, _exit_on_signal)
    try:
        yield
    finally:
        for number, handler in previous_handlers.items():
            signal.signal(number, handler or signal.SIG_DFL)
    _marker_path().unlink(missing_ok=True)
