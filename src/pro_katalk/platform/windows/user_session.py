"""The user's Windows session: is the screen locked, and how long since they touched the keyboard or mouse."""

import ctypes

# OpenInputDesktop access right; the call fails while the lock screen holds the input desktop
DESKTOP_SWITCH_DESKTOP = 0x0100
MILLISECONDS_PER_SECOND = 1000
# The tick counters are unsigned 32-bit and wrap after about 49 days; ctypes reads them as signed
TICK_MASK = 0xFFFFFFFF


class _LastInput(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]


def is_screen_locked() -> bool:
    user32 = ctypes.windll.user32
    desktop = user32.OpenInputDesktop(0, False, DESKTOP_SWITCH_DESKTOP)
    if not desktop:
        return True
    user32.CloseDesktop(desktop)
    return False


def seconds_since_user_input() -> float:
    last_input = _LastInput(ctypes.sizeof(_LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last_input)):
        return 0.0  # unknown counts as "just now": nothing is typed over the user
    idle_ticks = (ctypes.windll.kernel32.GetTickCount() - last_input.tick) & TICK_MASK
    return idle_ticks / MILLISECONDS_PER_SECOND
