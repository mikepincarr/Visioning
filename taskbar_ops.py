"""
taskbar_ops.py — Win32 taskbar & desktop icon utilities for Visioning.

  - get_taskbar_autohide / set_taskbar_autohide  via SHAppBarMessage (Shell API)
  - show_desktop_icons / hide_desktop_icons       via SHELLDLL_DefView visibility
"""

import ctypes
from ctypes import wintypes

import win32con
import win32gui

# ── Constants ─────────────────────────────────────────────────────────────────
ABM_GETSTATE    = 0x00000004
ABM_SETSTATE    = 0x0000000A
ABS_AUTOHIDE    = 0x00000001

# ── Win32 function bindings ───────────────────────────────────────────────────
_u32     = ctypes.windll.user32
_shell32 = ctypes.windll.shell32

# SHAppBarMessage
class APPBARDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize",           wintypes.DWORD),
        ("hWnd",             wintypes.HWND),
        ("uCallbackMessage", wintypes.UINT),
        ("uEdge",            wintypes.UINT),
        ("rc",               wintypes.RECT),
        ("lParam",           ctypes.c_long),
    ]

_shell32.SHAppBarMessage.restype  = ctypes.c_ulong
_shell32.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.POINTER(APPBARDATA)]


# ── Taskbar Auto-Hide ─────────────────────────────────────────────────────────
def _appbardata() -> APPBARDATA:
    abd = APPBARDATA()
    abd.cbSize = ctypes.sizeof(APPBARDATA)
    abd.hWnd   = win32gui.FindWindow("Shell_TrayWnd", None)
    return abd


def get_taskbar_autohide() -> bool:
    """Returns True if the taskbar is currently set to auto-hide."""
    abd   = _appbardata()
    state = _shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd))
    return bool(state & ABS_AUTOHIDE)


def set_taskbar_autohide(enable: bool) -> None:
    """Enables or disables taskbar auto-hide via SHAppBarMessage(ABM_SETSTATE)."""
    abd        = _appbardata()
    abd.lParam = ABS_AUTOHIDE if enable else 0
    _shell32.SHAppBarMessage(ABM_SETSTATE, ctypes.byref(abd))


# ── Desktop Icon Visibility ───────────────────────────────────────────────────
def _get_shelldll_defview() -> int | None:
    """
    Locates the SHELLDLL_DefView window that hosts desktop icons.
    Works with both the standard Progman host and the WorkerW host
    used by third-party wallpaper engines.
    """
    progman = win32gui.FindWindow("Progman", None)
    defview = win32gui.FindWindowEx(progman, 0, "SHELLDLL_DefView", None)
    if defview:
        return defview

    # Wallpaper-engine fallback: SHELLDLL_DefView is parented to a WorkerW.
    found: list[int] = []

    def _enum(hwnd, _):
        child = win32gui.FindWindowEx(hwnd, 0, "SHELLDLL_DefView", None)
        if child:
            found.append(child)
            return False
        return True

    win32gui.EnumWindows(_enum, None)
    return found[0] if found else None


def hide_desktop_icons() -> None:
    """Hides desktop icons by hiding the SHELLDLL_DefView window."""
    defview = _get_shelldll_defview()
    if defview and win32gui.IsWindowVisible(defview):
        win32gui.ShowWindow(defview, win32con.SW_HIDE)


def show_desktop_icons() -> None:
    """Restores desktop icons by making SHELLDLL_DefView visible."""
    defview = _get_shelldll_defview()
    if defview and not win32gui.IsWindowVisible(defview):
        win32gui.ShowWindow(defview, win32con.SW_SHOW)
