"""
Pure Win32 overlay manager for Visioning.

Uses win32gui.CreateWindowEx with WS_EX_LAYERED for reliable, flicker-free
dimming/tinting overlays.  Zero Qt widget dependencies — avoids all HWND
lifecycle and style-flag conflicts that plague QWidget-based overlays.
"""

import ctypes
import win32gui
import win32con

from win32_helper import (
    is_window_valid,
    get_window_rect,
    is_window_minimized,
    get_process_name,
)

# ── Low-level GDI helpers (ctypes — not available via pywin32) ───────────
_gdi32 = ctypes.windll.gdi32
_user32 = ctypes.windll.user32


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


# Per-overlay fill colour stored as a Win32 COLORREF (0x00BBGGRR).
_fill_colors: dict[int, int] = {}

# Per-overlay ruler settings (viewport height/width)
_ruler_settings: dict[int, int] = {}

# Per-overlay dynamic ruler center Y-coordinate
_ruler_centers: dict[int, int] = {}

# Color key used to make the ruler viewport transparent
_COLOR_KEY = 0x00FF00FF  # Magenta (0x00BBGGRR)


# ── WndProc message handlers ────────────────────────────────────────────
def _on_paint(hwnd, msg, wp, lp):
    """Fill the client area with the appropriate colour or ruler blinds."""
    hdc, ps = win32gui.BeginPaint(hwnd)
    l, t, r, b = win32gui.GetClientRect(hwnd)
    
    if hwnd in _ruler_settings:
        ruler_width = _ruler_settings[hwnd]
        h = b - t
        cy = _ruler_centers.get(hwnd, h // 2)
        v_start = max(0, cy - ruler_width // 2)
        v_end = min(h, cy + ruler_width // 2)
        
        # Draw top blinder (solid black)
        black_brush = _gdi32.CreateSolidBrush(0x00000000)
        rc_top = _RECT(l, t, r, v_start)
        _user32.FillRect(hdc, ctypes.byref(rc_top), black_brush)
        
        # Draw middle viewport (Magenta color key)
        key_brush = _gdi32.CreateSolidBrush(_COLOR_KEY)
        rc_mid = _RECT(l, v_start, r, v_end)
        _user32.FillRect(hdc, ctypes.byref(rc_mid), key_brush)
        
        # Draw bottom blinder (solid black)
        rc_bot = _RECT(l, v_end, r, b)
        _user32.FillRect(hdc, ctypes.byref(rc_bot), black_brush)
        
        _gdi32.DeleteObject(black_brush)
        _gdi32.DeleteObject(key_brush)
    else:
        colorref = _fill_colors.get(hwnd, 0)
        brush = _gdi32.CreateSolidBrush(colorref)
        rc = _RECT(l, t, r, b)
        _user32.FillRect(hdc, ctypes.byref(rc), brush)
        _gdi32.DeleteObject(brush)
        
    win32gui.EndPaint(hwnd, ps)
    return 0


def _on_erasebkgnd(hwnd, msg, wp, lp):
    return 1  # Suppress default erase — we paint everything ourselves.


# pywin32 accepts a dict {message_id: handler} as a WndProc.
_wndproc = {
    win32con.WM_PAINT: _on_paint,
    win32con.WM_ERASEBKGND: _on_erasebkgnd,
}

# ── Window-class registration (once per process) ────────────────────────
_CLASS_NAME = "VisioningOverlay"
_class_registered = False


def _ensure_class():
    global _class_registered
    if _class_registered:
        return
    wc = win32gui.WNDCLASS()
    wc.lpfnWndProc = _wndproc
    wc.lpszClassName = _CLASS_NAME
    wc.hInstance = win32gui.GetModuleHandle(None)
    wc.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
    win32gui.RegisterClass(wc)
    _class_registered = True


def _rgb_to_colorref(r: int, g: int, b: int) -> int:
    """Convert (R, G, B) each 0–255 to a Win32 COLORREF (0x00BBGGRR)."""
    return (b << 16) | (g << 8) | r


# ═══════════════════════════════════════════════════════════════════════
class OverlayManager:
    """Manages one or more pure-Win32 dimming / tinting overlays."""

    def __init__(self):
        _ensure_class()
        self._overlays: dict[int, int] = {}       # target_hwnd → overlay_hwnd
        self._ruler_overlays: dict[int, int] = {} # target_hwnd → ruler_overlay_hwnd
        self._process_names: dict[int, str | None] = {}

        self._ruler_width: int = 100
        self._ruler_opacity: float = 0.0

    # ── public helpers ──────────────────────────────────────────────
    @property
    def targets(self) -> dict[int, int]:
        """Snapshot of {target_hwnd: overlay_hwnd}."""
        return dict(self._overlays)

    def process_name_for(self, target_hwnd: int) -> str | None:
        return self._process_names.get(target_hwnd)

    # ── add / remove ────────────────────────────────────────────────
    def add_target(self, target_hwnd: int, initial_alpha: int = 0) -> int | None:
        if target_hwnd in self._overlays:
            return self._overlays[target_hwnd]
        rect = get_window_rect(target_hwnd)
        if not rect:
            return None
        x, y, r, b = rect

        hinst = win32gui.GetModuleHandle(None)
        
        # 1. Create main dimming/tinting overlay
        overlay = win32gui.CreateWindowEx(
            win32con.WS_EX_LAYERED
            | win32con.WS_EX_TRANSPARENT
            | win32con.WS_EX_NOACTIVATE
            | win32con.WS_EX_TOOLWINDOW
            | win32con.WS_EX_TOPMOST,
            _CLASS_NAME,
            "",                   # empty title
            win32con.WS_POPUP,
            x, y, r - x, b - y,
            0, 0, hinst, None,
        )
        if not overlay:
            return None

        # Bind Z-order: overlay sits directly above the target window.
        try:
            win32gui.SetWindowLong(overlay, win32con.GWL_HWNDPARENT, target_hwnd)
        except Exception:
            pass

        # Apply current colour + initial_alpha.
        _fill_colors[overlay] = 0
        try:
            win32gui.SetLayeredWindowAttributes(
                overlay, 0, initial_alpha, win32con.LWA_ALPHA
            )
        except Exception:
            pass

        # 2. Create secondary ruler blinder overlay
        ruler_overlay = win32gui.CreateWindowEx(
            win32con.WS_EX_LAYERED
            | win32con.WS_EX_TRANSPARENT
            | win32con.WS_EX_NOACTIVATE
            | win32con.WS_EX_TOOLWINDOW
            | win32con.WS_EX_TOPMOST,
            _CLASS_NAME,
            "",
            win32con.WS_POPUP,
            x, y, r - x, b - y,
            0, 0, hinst, None,
        )
        if ruler_overlay:
            try:
                win32gui.SetWindowLong(ruler_overlay, win32con.GWL_HWNDPARENT, target_hwnd)
            except Exception:
                pass
            
            _ruler_settings[ruler_overlay] = self._ruler_width
            _ruler_centers[ruler_overlay] = (b - y) // 2
            ruler_alpha = int(self._ruler_opacity / 100.0 * 255)
            try:
                win32gui.SetLayeredWindowAttributes(
                    ruler_overlay, _COLOR_KEY, ruler_alpha, win32con.LWA_COLORKEY | win32con.LWA_ALPHA
                )
            except Exception:
                pass
            
            self._ruler_overlays[target_hwnd] = ruler_overlay

        # Show immediately if target isn't minimized.
        if not is_window_minimized(target_hwnd):
            win32gui.ShowWindow(overlay, win32con.SW_SHOWNOACTIVATE)
            if ruler_overlay and self._ruler_opacity > 0:
                win32gui.ShowWindow(ruler_overlay, win32con.SW_SHOWNOACTIVATE)

        self._overlays[target_hwnd] = overlay
        self._process_names[target_hwnd] = get_process_name(target_hwnd)
        return overlay

    def update_overlay_color(self, target_hwnd: int, dim_opacity: float, warm_tint: float, warm_rgb: tuple[int, int, int] = (255, 140, 50)) -> None:
        overlay = self._overlays.get(target_hwnd)
        if not overlay:
            return
        max_warm = warm_tint * 0.5
        alpha_f = max(dim_opacity, max_warm)
        if alpha_f > 0:
            ratio = max_warm / alpha_f
            r = int(warm_rgb[0] * ratio)
            g = int(warm_rgb[1] * ratio)
            b = int(warm_rgb[2] * ratio)
            colorref = _rgb_to_colorref(r, g, b)
        else:
            colorref = 0
        _fill_colors[overlay] = colorref
        try:
            win32gui.InvalidateRect(overlay, None, True)
        except Exception:
            pass

    def remove_target(self, target_hwnd: int) -> None:
        overlay = self._overlays.pop(target_hwnd, None)
        ruler_overlay = self._ruler_overlays.pop(target_hwnd, None)
        self._process_names.pop(target_hwnd, None)
        
        if overlay:
            _fill_colors.pop(overlay, None)
            try:
                win32gui.DestroyWindow(overlay)
            except Exception:
                pass
                
        if ruler_overlay:
            _ruler_settings.pop(ruler_overlay, None)
            _ruler_centers.pop(ruler_overlay, None)
            try:
                win32gui.DestroyWindow(ruler_overlay)
            except Exception:
                pass

    def clear_all(self) -> None:
        for t in list(self._overlays):
            self.remove_target(t)

    # ── settings ────────────────────────────────────────────────────
    def update_ruler_settings(self, ruler_width: int, ruler_opacity: float) -> None:
        self._ruler_width = ruler_width
        self._ruler_opacity = ruler_opacity
        
        alpha = int(ruler_opacity / 100.0 * 255)
        
        for target, ruler_overlay in self._ruler_overlays.items():
            _ruler_settings[ruler_overlay] = ruler_width
            
            try:
                win32gui.InvalidateRect(ruler_overlay, None, True)
                
                win32gui.SetLayeredWindowAttributes(
                    ruler_overlay, _COLOR_KEY, alpha, win32con.LWA_COLORKEY | win32con.LWA_ALPHA
                )
                
                if alpha > 0 and not is_window_minimized(target):
                    if not win32gui.IsWindowVisible(ruler_overlay):
                        win32gui.ShowWindow(ruler_overlay, win32con.SW_SHOWNOACTIVATE)
                else:
                    if win32gui.IsWindowVisible(ruler_overlay):
                        win32gui.ShowWindow(ruler_overlay, win32con.SW_HIDE)
            except Exception:
                pass

    # ── tracking (call every ~20 ms from a QTimer) ──────────────────
    def track_all(self) -> list[int]:
        invalid: list[int] = []

        # Only poll cursor position when the ruler is actually active.
        ruler_active = self._ruler_opacity > 0
        if ruler_active:
            try:
                mx, my = win32gui.GetCursorPos()
            except Exception:
                mx, my = 0, 0

        for target, overlay in list(self._overlays.items()):
            if not is_window_valid(target):
                invalid.append(target)
                continue

            ruler_overlay = self._ruler_overlays.get(target)

            if is_window_minimized(target):
                if win32gui.IsWindowVisible(overlay):
                    win32gui.ShowWindow(overlay, win32con.SW_HIDE)
                if ruler_overlay and win32gui.IsWindowVisible(ruler_overlay):
                    win32gui.ShowWindow(ruler_overlay, win32con.SW_HIDE)
                continue

            rect = get_window_rect(target)
            if not rect:
                continue
            x, y, r, b = rect

            if ruler_overlay and ruler_active and not win32gui.IsWindowVisible(ruler_overlay):
                win32gui.ShowWindow(ruler_overlay, win32con.SW_SHOWNOACTIVATE)

            # Update dynamic ruler center only when ruler is active and cursor is inside window
            if ruler_overlay and ruler_active:
                h = b - y
                if ruler_overlay not in _ruler_centers:
                    _ruler_centers[ruler_overlay] = h // 2

                if x <= mx < r and y <= my < b:
                    rel_y = my - y
                    rel_y = max(0, min(h, rel_y))
                    if _ruler_centers[ruler_overlay] != rel_y:
                        _ruler_centers[ruler_overlay] = rel_y
                        try:
                            win32gui.InvalidateRect(ruler_overlay, None, True)
                        except Exception:
                            pass

            try:
                win32gui.SetWindowPos(
                    overlay, win32con.HWND_TOPMOST,
                    x, y, r - x, b - y,
                    win32con.SWP_NOACTIVATE,
                )
                if ruler_overlay and ruler_active:
                    win32gui.SetWindowPos(
                        ruler_overlay, win32con.HWND_TOPMOST,
                        x, y, r - x, b - y,
                        win32con.SWP_NOACTIVATE,
                    )
            except Exception:
                pass

        return invalid

    # ── cleanup ─────────────────────────────────────────────────────
    def cleanup(self) -> None:
        self.clear_all()
