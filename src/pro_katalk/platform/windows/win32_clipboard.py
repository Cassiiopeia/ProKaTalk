"""Windows clipboard: put files on it for a paste, and give the user back what was there."""

import struct
import time

import win32clipboard
import win32con

# Kept and put back: files, text, picture (other formats cannot be copied back)
RESTORABLE_FORMATS = (win32con.CF_HDROP, win32con.CF_UNICODETEXT, win32con.CF_DIB)
# Another program may hold the clipboard for a moment
OPEN_ATTEMPTS = 10
OPEN_RETRY_SECONDS = 0.05


def _open_clipboard() -> None:
    for attempt in range(1, OPEN_ATTEMPTS + 1):
        try:
            win32clipboard.OpenClipboard()
            return
        except win32clipboard.error:
            if attempt == OPEN_ATTEMPTS:
                raise
            time.sleep(OPEN_RETRY_SECONDS)


def _build_file_drop(file_paths) -> bytes:
    """DROPFILES: file list offset 20, point 0/0, not in client area, wide characters; names end with a double NUL."""
    header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    names = "".join(path + "\0" for path in file_paths) + "\0"
    return header + names.encode("utf-16-le")


def _replace_clipboard(contents: list[tuple[int, object]]) -> None:
    _open_clipboard()
    try:
        win32clipboard.EmptyClipboard()
        for clipboard_format, value in contents:
            win32clipboard.SetClipboardData(clipboard_format, value)
    finally:
        win32clipboard.CloseClipboard()


def put_files(file_paths: list[str]) -> None:
    """The files as Explorer copies them (CF_HDROP): the app treats a paste as a file drop."""
    _replace_clipboard([(win32con.CF_HDROP, _build_file_drop(file_paths))])


def save_contents() -> list[tuple[int, object]]:
    """Read before the files are put on the clipboard (files come back as paths, so they are rebuilt)."""
    _open_clipboard()
    try:
        contents = []
        for clipboard_format in RESTORABLE_FORMATS:
            if not win32clipboard.IsClipboardFormatAvailable(clipboard_format):
                continue
            value = win32clipboard.GetClipboardData(clipboard_format)
            if clipboard_format == win32con.CF_HDROP:
                value = _build_file_drop(value)
            contents.append((clipboard_format, value))
        return contents
    finally:
        win32clipboard.CloseClipboard()


def restore_contents(contents: list[tuple[int, object]]) -> None:
    """A busy clipboard must not turn a finished send into an error."""
    try:
        _replace_clipboard(contents)
    except win32clipboard.error:
        pass  # the send result matters more than the clipboard
