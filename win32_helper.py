"""
win32_helper.py — Visioning window enumeration and Win32 utilities.

list_visible_windows() uses the same filtering logic as the Windows taskbar:
only windows that actually appear as taskbar buttons are returned.
"""

import ctypes
from ctypes import wintypes
import win32gui
import win32con
import win32process
import psutil

# Load dwmapi.dll and configure DwmGetWindowAttribute
try:
    dwmapi = ctypes.WinDLL("dwmapi")
    DwmGetWindowAttribute = dwmapi.DwmGetWindowAttribute
    DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    DwmGetWindowAttribute.restype = ctypes.HRESULT
except Exception:
    DwmGetWindowAttribute = None

DWMWA_CLOAKED = 14

_EXCLUDED_TITLES = {"Program Manager", "Start", "Visioning - Eye Care"}


def _is_taskbar_window(hwnd: int) -> bool:
    """
    Returns True if this HWND is a genuine, user-facing application window
    that would appear on the Windows taskbar.  Mirrors the taskbar's own rules:

      1. Must be visible.
      2. Must have a non-empty title.
      3. Must not be a WS_EX_TOOLWINDOW  (unless also WS_EX_APPWINDOW).
      4. Must not be an owned (child) top-level popup — taskbar skips those
         unless they have WS_EX_APPWINDOW.
      5. Must not be a cloaked window (e.g. UWP background hosts).
    """
    if not win32gui.IsWindowVisible(hwnd):
        return False

    title = win32gui.GetWindowText(hwnd)
    if not title or title in _EXCLUDED_TITLES:
        return False

    ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    has_tool = bool(ex_style & win32con.WS_EX_TOOLWINDOW)
    has_app  = bool(ex_style & win32con.WS_EX_APPWINDOW)

    # A pure tool-window without WS_EX_APPWINDOW is hidden from the taskbar.
    if has_tool and not has_app:
        return False

    # Cloaked check (UWP virtual desktop ghosts, etc.)
    if DwmGetWindowAttribute is not None:
        cloaked = ctypes.c_int(0)
        hr = DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if hr == 0 and cloaked.value:
            return False

    # Owned windows without WS_EX_APPWINDOW are skipped by the taskbar
    # (they live under their owner's button).
    owner = win32gui.GetWindow(hwnd, win32con.GW_OWNER)
    if owner and not has_app:
        return False

    return True


def list_visible_windows() -> list[tuple[int, str]]:
    """
    Returns [(hwnd, title), ...] sorted alphabetically — only windows that
    appear on the Windows taskbar (same filtering logic).
    """
    result: list[tuple[int, str]] = []

    def _cb(hwnd, _):
        if _is_taskbar_window(hwnd):
            result.append((hwnd, win32gui.GetWindowText(hwnd)))
        return True

    win32gui.EnumWindows(_cb, None)
    result.sort(key=lambda x: x[1].lower())
    return result


def is_window_valid(hwnd: int) -> bool:
    try:
        return bool(win32gui.IsWindow(hwnd))
    except Exception:
        return False


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    try:
        return win32gui.GetWindowRect(hwnd)
    except Exception:
        return None


def is_window_minimized(hwnd: int) -> bool:
    try:
        return win32gui.GetWindowPlacement(hwnd)[1] == win32con.SW_SHOWMINIMIZED
    except Exception:
        return False


def get_process_name(hwnd: int) -> str | None:
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return psutil.Process(pid).name()
    except Exception:
        return None
