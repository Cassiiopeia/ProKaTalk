"""Every win32 call that reads or drives a window; the send checks live in chat_window.py."""

import ctypes
import os
import struct
import time
from ctypes import wintypes

import win32api
import win32con
import win32gui
import win32process

from pro_katalk.platform.windows.screen_elements import KAKAOTALK_PROCESS_NAME

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
IMAGE_PATH_CHARACTERS = 1024
KEY_PRESS_SETTLE_SECONDS = 0.05
GMEM_MOVEABLE_ZEROED = 0x42
BASE_DPI = 96


class _GuiThreadInfo(ctypes.Structure):
    """Win32 GUITHREADINFO: which control has keyboard focus, across processes."""

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


def _process_name(window_handle: int) -> str:
    process_id = win32process.GetWindowThreadProcessId(window_handle)[1]
    try:
        process = win32api.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
    except win32api.error:
        return ""
    path = ctypes.create_unicode_buffer(IMAGE_PATH_CHARACTERS)
    length = wintypes.DWORD(IMAGE_PATH_CHARACTERS)
    try:
        ctypes.windll.kernel32.QueryFullProcessImageNameW(int(process), 0, path, ctypes.byref(length))
    finally:
        win32api.CloseHandle(process)
    return os.path.basename(path.value)


class Win32Desktop:
    def list_kakaotalk_windows(self) -> list[int]:
        """Visible top-level windows of the KakaoTalk process."""
        handles: list[int] = []

        def visit(window_handle: int, _) -> bool:
            if win32gui.IsWindowVisible(window_handle) and _process_name(window_handle).lower() == KAKAOTALK_PROCESS_NAME.lower():
                handles.append(window_handle)
            return True

        win32gui.EnumWindows(visit, None)
        return handles

    def list_child_controls(self, window_handle: int, class_name: str, visible_only: bool = True) -> list[int]:
        controls: list[int] = []

        def visit(control_handle: int, _) -> bool:
            if win32gui.GetClassName(control_handle) == class_name and (
                not visible_only or win32gui.IsWindowVisible(control_handle)
            ):
                controls.append(control_handle)
            return True

        win32gui.EnumChildWindows(window_handle, visit, None)
        return controls

    def is_password_control(self, control_handle: int) -> bool:
        return bool(win32gui.GetWindowLong(control_handle, win32con.GWL_STYLE) & win32con.ES_PASSWORD)

    def window_texts(self, window_handle: int) -> list[str]:
        """The window's own title and the text of every child control that has one."""
        texts = [win32gui.GetWindowText(window_handle)]

        def visit(control_handle: int, _) -> bool:
            texts.append(win32gui.GetWindowText(control_handle))
            return True

        try:
            win32gui.EnumChildWindows(window_handle, visit, None)
        except win32gui.error:
            pass  # a window without children reports an error instead of an empty list
        return [text for text in texts if text]

    def window_class(self, window_handle: int) -> str:
        return win32gui.GetClassName(window_handle)

    def window_title(self, window_handle: int) -> str:
        return win32gui.GetWindowText(window_handle)

    def window_size(self, window_handle: int) -> tuple[int, int]:
        left, top, right, bottom = win32gui.GetWindowRect(window_handle)
        return right - left, bottom - top

    def scale(self, window_handle: int) -> float:
        """This process's pixels per 100% pixel: Windows already scales sizes back for a process not DPI aware."""
        awareness = ctypes.c_int()
        ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(awareness))
        return ctypes.windll.user32.GetDpiForWindow(window_handle) / BASE_DPI if awareness.value else 1.0

    def foreground_window(self) -> int:
        return win32gui.GetForegroundWindow()

    def focused_control(self, window_handle: int) -> int:
        thread_id = win32process.GetWindowThreadProcessId(window_handle)[0]
        information = _GuiThreadInfo()
        information.cbSize = ctypes.sizeof(_GuiThreadInfo)
        if not ctypes.windll.user32.GetGUIThreadInfo(thread_id, ctypes.byref(information)):
            return 0
        return information.hwndFocus or 0

    def focus_control(self, window_handle: int, control_handle: int) -> None:
        """Bring the window forward and give the control the keyboard; Windows may refuse, so callers check."""
        if win32gui.IsIconic(window_handle):
            win32gui.ShowWindow(window_handle, win32con.SW_RESTORE)
        current_thread = win32api.GetCurrentThreadId()
        target_thread = win32process.GetWindowThreadProcessId(window_handle)[0]
        foreground_thread = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[0]
        attached_threads = []
        try:
            for thread_id in {target_thread, foreground_thread} - {current_thread, 0}:
                win32process.AttachThreadInput(current_thread, thread_id, True)
                attached_threads.append(thread_id)
            win32gui.SetForegroundWindow(window_handle)
            win32gui.SetFocus(control_handle)
        except win32gui.error:
            pass  # Windows may refuse the focus; the caller checks who has it before typing
        finally:
            for thread_id in attached_threads:
                win32process.AttachThreadInput(current_thread, thread_id, False)

    def control_text(self, control_handle: int) -> str:
        length = win32gui.SendMessage(control_handle, win32con.WM_GETTEXTLENGTH, 0, 0)
        text = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.SendMessageW(control_handle, win32con.WM_GETTEXT, length + 1, text)
        return text.value

    def control_text_length(self, control_handle: int) -> int:
        """Only the length: Windows hands the text of a password field to no other program."""
        return win32gui.SendMessage(control_handle, win32con.WM_GETTEXTLENGTH, 0, 0)

    def set_control_text(self, control_handle: int, text: str) -> None:
        """Replace everything as an edit: KakaoTalk ignores Enter for text set without a change notice (WM_SETTEXT)."""
        ctypes.windll.user32.SendMessageW(control_handle, win32con.EM_SETSEL, 0, -1)
        ctypes.windll.user32.SendMessageW(control_handle, win32con.EM_REPLACESEL, True, ctypes.c_wchar_p(text))

    def press_enter(self) -> None:
        """A real key event: it goes to whatever has the keyboard, so check focus immediately before."""
        win32api.keybd_event(win32con.VK_RETURN, 0, 0, 0)
        time.sleep(KEY_PRESS_SETTLE_SECONDS)
        win32api.keybd_event(win32con.VK_RETURN, 0, win32con.KEYEVENTF_KEYUP, 0)

    def close_window(self, window_handle: int) -> None:
        win32gui.PostMessage(window_handle, win32con.WM_CLOSE, 0, 0)

    def drop_files(self, window_handle: int, file_paths: list[str]) -> None:
        """The files as dropped on the window: the app answers with its own send dialog. Ctrl+V of files does nothing in it."""
        # DROPFILES header: file list offset 20, point 0/0, not in client area, wide characters; names end with a double NUL
        header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
        names = "".join(path + "\0" for path in file_paths) + "\0"
        data = header + names.encode("utf-16-le")
        kernel32 = ctypes.windll.kernel32
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.restype = ctypes.c_void_p
        memory = kernel32.GlobalAlloc(GMEM_MOVEABLE_ZEROED, len(data))
        ctypes.memmove(kernel32.GlobalLock(ctypes.c_void_p(memory)), data, len(data))
        kernel32.GlobalUnlock(ctypes.c_void_p(memory))
        # The app owns the memory from here and frees it (DragFinish)
        win32gui.PostMessage(window_handle, win32con.WM_DROPFILES, memory, 0)

    def press_escape(self) -> None:
        self._press_key_combination(None, win32con.VK_ESCAPE)

    def _press_key_combination(self, modifier_key: int | None, key: int) -> None:
        if modifier_key is not None:
            win32api.keybd_event(modifier_key, 0, 0, 0)
        win32api.keybd_event(key, 0, 0, 0)
        time.sleep(KEY_PRESS_SETTLE_SECONDS)
        win32api.keybd_event(key, 0, win32con.KEYEVENTF_KEYUP, 0)
        if modifier_key is not None:
            win32api.keybd_event(modifier_key, 0, win32con.KEYEVENTF_KEYUP, 0)
