"""The win32 calls reading a room needs on top of sending: pictures, background clicks, shortcuts, save dialogs."""

import ctypes
import time
from pathlib import Path

import win32api
import win32con
import win32gui
import win32ui
from PIL import Image

from pro_katalk.platform.windows.picture_text import read_picture_text
from pro_katalk.platform.windows.win32_desktop import Win32Desktop

PRINT_WINDOW_FULL_CONTENT = 2
PER_MONITOR_DPI_AWARE = 2
WHEEL_STEP = 120
INPUT_SETTLE_SECONDS = 0.05
# Held down now, or pressed since the last read
KEY_PRESSED_BITS = 0x8001
# Mouse buttons and the keys a person types with. Not the last input time: other programs on a PC
# (keyboard security, device agents) keep changing it while nobody touches anything
PERSON_KEYS = (
    0x01,
    0x02,
    0x04,
    0x08,
    0x09,
    0x0D,
    0x10,
    0x11,
    0x12,
    0x15,
    0x19,
    0x1B,
    *range(0x20, 0x2F),
    *range(0x30, 0x3A),
    *range(0x41, 0x5E),
    *range(0x60, 0x7C),
    *range(0xBA, 0xC1),
    *range(0xDB, 0xDF),
)


class Win32RoomDesktop(Win32Desktop):
    def __init__(self):
        # Without this a scaled display reports window sizes that do not match the pixels captured
        ctypes.windll.shcore.SetProcessDpiAwareness(PER_MONITOR_DPI_AWARE)

    def cursor_position(self) -> tuple[int, int]:
        return win32api.GetCursorPos()

    def has_new_key_press(self) -> bool:
        """A mouse button or key pressed since the last call; clicks and wheel sent to a window do not count"""
        # A list, so that every key is read and cleared
        return any([win32api.GetAsyncKeyState(key) & KEY_PRESSED_BITS for key in PERSON_KEYS])

    def bring_to_front(self, window_handle: int) -> None:
        # Focus on the window itself: the program keeps its own inner focus
        self.focus_control(window_handle, window_handle)

    def control_box(self, window_handle: int, control_handle: int) -> tuple[int, int, int, int]:
        """The control's rectangle inside its top-level window."""
        window_left, window_top = win32gui.GetWindowRect(window_handle)[:2]
        left, top, right, bottom = win32gui.GetWindowRect(control_handle)
        return left - window_left, top - window_top, right - window_left, bottom - window_top

    def capture_window(self, window_handle: int) -> Image.Image:
        """The window's own picture, also when another window covers it."""
        width, height = self.window_size(window_handle)
        window_context = win32gui.GetWindowDC(window_handle)
        source = win32ui.CreateDCFromHandle(window_context)
        memory = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        try:
            bitmap.CreateCompatibleBitmap(source, width, height)
            memory.SelectObject(bitmap)
            ctypes.windll.user32.PrintWindow(window_handle, memory.GetSafeHdc(), PRINT_WINDOW_FULL_CONTENT)
            return Image.frombuffer("RGB", (width, height), bitmap.GetBitmapBits(True), "raw", "BGRX", 0, 1)
        finally:
            win32gui.DeleteObject(bitmap.GetHandle())
            memory.DeleteDC()
            source.DeleteDC()
            win32gui.ReleaseDC(window_handle, window_context)

    def picture_text(self, window_handle: int) -> str:
        """Words drawn in the window, for dialogs that have no text to ask for; "" when unreadable."""
        try:
            return read_picture_text(self.capture_window(window_handle))
        except Exception:  # whatever failed, the caller still has its general answer
            return ""

    def is_owned_by(self, window_handle: int, owner_handle: int) -> bool:
        """Through the chain of owners, so a message box of our own dialog counts too."""
        try:
            owner = win32gui.GetWindow(window_handle, win32con.GW_OWNER)
            while owner and owner != owner_handle:
                owner = win32gui.GetWindow(owner, win32con.GW_OWNER)
        except win32gui.error:  # gone meanwhile: nothing of ours to touch
            return False
        return owner == owner_handle

    def post_click(self, window_handle: int, x: int, y: int, hold_seconds: float = INPUT_SETTLE_SECONDS) -> None:
        """Click a point of the window without moving the user's mouse."""
        window_left, window_top = win32gui.GetWindowRect(window_handle)[:2]
        screen_x, screen_y = window_left + x, window_top + y
        target = window_handle

        def visit(control_handle: int, _) -> bool:
            nonlocal target
            left, top, right, bottom = win32gui.GetWindowRect(control_handle)
            is_under_point = left <= screen_x < right and top <= screen_y < bottom
            is_scroll_bar = win32gui.GetClassName(control_handle).startswith("_EVA_CustomScroll")
            if win32gui.IsWindowVisible(control_handle) and is_under_point and not is_scroll_bar:
                target = control_handle
            return True

        try:
            win32gui.EnumChildWindows(window_handle, visit, None)
        except win32gui.error:
            pass  # a window without children reports an error instead of an empty list
        client_x, client_y = win32gui.ScreenToClient(target, (screen_x, screen_y))
        position = (client_y << 16) | (client_x & 0xFFFF)
        win32gui.PostMessage(target, win32con.WM_MOUSEMOVE, 0, position)
        win32gui.PostMessage(target, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, position)
        time.sleep(hold_seconds)
        win32gui.PostMessage(target, win32con.WM_LBUTTONUP, 0, position)

    def click_control(self, window_handle: int, control_handle: int) -> None:
        """Click the middle of a control's place, also while the control is still hidden (it appears when clicked)."""
        left, top, right, bottom = self.control_box(window_handle, control_handle)
        self.post_click(window_handle, (left + right) // 2, (top + bottom) // 2)

    def post_wheel(self, control_handle: int, notches: int) -> None:
        """Positive scrolls toward older messages."""
        left, top, right, bottom = win32gui.GetWindowRect(control_handle)
        position = (((top + bottom) // 2) << 16) | (((left + right) // 2) & 0xFFFF)
        step = WHEEL_STEP if notches > 0 else -WHEEL_STEP
        for _ in range(abs(notches)):
            win32gui.PostMessage(control_handle, win32con.WM_MOUSEWHEEL, (step & 0xFFFF) << 16, position)
            time.sleep(INPUT_SETTLE_SECONDS)

    def _press(self, *keys: int) -> None:
        """Real key events: they go to whatever has the keyboard, so check the foreground immediately before."""
        for key in keys:
            win32api.keybd_event(key, 0, 0, 0)
        time.sleep(INPUT_SETTLE_SECONDS)
        for key in reversed(keys):
            win32api.keybd_event(key, 0, win32con.KEYEVENTF_KEYUP, 0)

    def press_export_shortcut(self) -> None:
        self._press(win32con.VK_CONTROL, ord("S"))

    def press_drawer_shortcut(self) -> None:
        self._press(win32con.VK_CONTROL, ord("J"))

    def press_search_shortcut(self) -> None:
        self._press(win32con.VK_CONTROL, ord("F"))

    def press_escape(self) -> None:
        self._press(win32con.VK_ESCAPE)

    def has_control(self, window_handle: int, class_name: str, control_id: int) -> bool:
        controls = self.list_child_controls(window_handle, class_name, visible_only=False)
        return any(win32gui.GetDlgCtrlID(control) == control_id for control in controls)

    def save_in_dialog(self, dialog_handle: int, file_name_control_id: int, save_button_id: int, path: Path) -> bool:
        """Type the path into the standard save dialog and press its save button."""
        fields: list[int] = []

        def visit(control_handle: int, _) -> bool:
            if win32gui.GetClassName(control_handle) == "Edit" and win32gui.GetDlgCtrlID(control_handle) == file_name_control_id:
                fields.append(control_handle)
            return True

        win32gui.EnumChildWindows(dialog_handle, visit, None)
        if not fields:
            return False
        win32gui.SendMessage(fields[0], win32con.WM_SETTEXT, 0, str(path))
        win32gui.PostMessage(win32gui.GetDlgItem(dialog_handle, save_button_id), win32con.BM_CLICK, 0, 0)
        return True
