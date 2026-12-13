"""One command at a time drives KakaoTalk: they share its keyboard focus, clipboard, search box and caches."""

import sys
from contextlib import contextmanager

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_temporary_folder

# A folder of its own: `discard` only deletes the files directly in the temporary folder
LOCK_FOLDER_NAME = "lock"
LOCK_FILE_NAME = "screen.lock"


def _lock_without_waiting(handle) -> None:
    """The system drops the lock when the process ends, so a killed command never blocks the next one."""
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def hold_screen_lock():
    folder = resolve_temporary_folder() / LOCK_FOLDER_NAME
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / LOCK_FILE_NAME, "ab") as handle:
        try:
            _lock_without_waiting(handle)
        except OSError as error:
            raise ProKaTalkError(
                "another_command_running",
                "Another pro-katalk command is using KakaoTalk; nothing was done",
                ["Wait for it to finish, then run again"],
            ) from error
        yield
