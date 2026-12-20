import sys
import ctypes
from ctypes import wintypes
import os
import threading

# Switch thread desktop at startup (required for isolated environments)
user32 = ctypes.windll.user32
h_desk = user32.OpenDesktopW("Default", 0, False, 0x10000000)
if h_desk:
    user32.SetThreadDesktop(h_desk)

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QSlider, QCheckBox, QSystemTrayIcon,
    QMenu, QListWidget, QLineEdit, QSizePolicy, QToolTip, QDialog, QScrollArea
)
from PyQt6.QtCore import Qt, QTimer, QVariantAnimation, QPoint, QSize
from PyQt6.QtGui import QIcon, QAction, QColor, QPainter, QBrush, QPixmap, QFont
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from win32_helper import list_visible_windows, is_window_valid
from overlay import OverlayManager
from taskbar_ops import (
    get_taskbar_autohide, set_taskbar_autohide,
    hide_desktop_icons, show_desktop_icons,
)
import win32con
import win32gui
import win32api

if getattr(sys, 'frozen', False):
    BASE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Hardcoded startup defaults ────────────────────────────────────────────────
DEFAULT_DIM    = 35   # %
DEFAULT_WARM   = 15   # %
DEFAULT_RW     = 60   # px
DEFAULT_RO     = 0    # % — ruler off at startup (0% CPU overhead)

# ── System font stack (Google Sans-like, no bundled fonts) ───────────────────

# ── Stylesheet Template ───────────────────────────────────────────────────────
STYLE = """
QMainWindow, QWidget#central { background-color: #000000; }
QLabel {
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 15px;
}
QLabel#title {
    font-size: 26px;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-weight: bold;
    color: #F2F2F4;
    margin-bottom: 2px;
}
QLabel#subtitle {
    font-size: 14px;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    color: #8E8E93;
    margin-bottom: 4px;
}
QLabel#timer_label {
    font-size: 22px;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    color: #F2F2F4;
    letter-spacing: 1px;
}
QComboBox {
    background-color: #0A0A0A;
    border: 1px solid #3A3A3C;
    border-radius: 6px;
    padding: 0px 12px;
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
    min-height: 32px;
    max-height: 32px;
}
QComboBox:hover { border: 1px solid #8E8E93; background-color: #1C1C1E; }
QComboBox::drop-down { border: none; width: 30px; }
QComboBox::down-arrow {
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 5px solid #C9C9CC;
    width: 0; height: 0;
    margin-right: 10px;
}
QComboBox QAbstractItemView {
    background-color: #0A0A0A;
    border: 1px solid #3A3A3C;
    selection-background-color: #3A3A3C;
    selection-color: #F2F2F4;
    color: #C9C9CC;
    outline: none;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
}
QLineEdit {
    background-color: #0A0A0A;
    border: 1px solid #3A3A3C;
    border-radius: 6px;
    padding: 0px 8px;
    color: #F2F2F4;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
    min-height: 32px;
    max-height: 32px;
}
QLineEdit:focus { border: 1px solid #8E8E93; }
QPushButton {
    background-color: #141416;
    border: 1px solid #3A3A3C;
    border-radius: 6px;
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
    padding: 0px 16px;
    min-height: 32px;
    max-height: 32px;
}
QPushButton:hover  { background-color: #3A3A3C; color: #F2F2F4; border-color: #8E8E93; }
QPushButton:pressed { background-color: #232326; }
QListWidget {
    background-color: #0A0A0A;
    border: 1px solid #3A3A3C;
    border-radius: 6px;
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
    padding: 4px;
}
QListWidget::item { padding: 4px; border-radius: 4px; }
QListWidget::item:hover    { background-color: #1C1C1E; }
QListWidget::item:selected { background-color: #3A3A3C; color: #F2F2F4; }
QSlider::groove:horizontal {
    border: 1px solid #3A3A3C;
    height: 5px;
    background: #0A0A0A;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: #8E8E93; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #F2F2F4;
    border: 1px solid #8E8E93;
    width: 14px; height: 14px;
    margin-top: -5px; margin-bottom: -5px;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover { background: #C0C0C0; border-color: #C0C0C0; }
QCheckBox {
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
}
QCheckBox::indicator {
    width: 14px; height: 14px;
    border-radius: 3px;
    border: 1px solid #3A3A3C;
    background: #0A0A0A;
}
QCheckBox::indicator:checked { background: #8E8E93; border-color: #8E8E93; }
QToolTip {
    background-color: #141416;
    color: #C9C9CC;
    border: 1px solid #3A3A3C;
    border-radius: 4px;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 13px;
    padding: 5px;
}
QPushButton#focus_btn {
    background-color: #141416;
    border: 1px solid #3A3A3C;
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
    padding: 0px 14px;
    min-height: 32px;
    max-height: 32px;
}
QPushButton#focus_btn:hover { background-color: #3A3A3C; color: #F2F2F4; }
QPushButton#focus_btn:checked {
    background-color: #3A3A3C;
    border: 1px solid #8E8E93;
    color: #F2F2F4;
}
QPushButton#disable_focus_btn {
    background-color: #141416;
    border: 1px solid #3A3A3C;
    color: #C9C9CC;
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 14px;
    padding: 0px 14px;
    min-height: 32px;
    max-height: 32px;
}
QPushButton#disable_focus_btn:hover { background-color: #3A3A3C; color: #F2F2F4; }
QWidget#focus_panel {
    background-color: #0A0A0A;
    border: 1px solid #3A3A3C;
    border-radius: 6px;
}
"""

# Height the collapsible Focus Mode panel expands TO (px)
_FOCUS_PANEL_HEIGHT = 148

# ── FAQ content (shown in the FAQ dialog) ─────────────────────────────────────
FAQ_TEXT = """
<b>What does Visioning do?</b><br>
Visioning places transparent overlays on top of your windows to lower
screen brightness and filter blue light, reducing eye strain in dark rooms.<br><br>
<b>How do I dim a window?</b><br>
Press "Detect running apps", choose a window from the dropdown and an
overlay is created on top of it. Double-click an entry in the list (or
select it and press "Stop dimming selected") to remove it.<br><br>
<b>What do the sliders do?</b><br>
Dimming intensity sets how dark the overlay is (0-80%). Warm tint adds an
orange cast that cancels blue light (0-100%). Changes apply live to every
active overlay.<br><br>
<b>What is focus mode?</b><br>
Adds a horizontal slit that follows your cursor and dims the area above
and below it on the selected windows, so only the line you are reading
stays clear.<br><br>
<b>What is Visioning full?</b><br>
Covers the entire screen with a single overlay using the current dimming
and warm tint values, and disables all per-window overlays.<br><br>
<b>Auto-hide taskbar / Hide desktop icons</b><br>
System toggles for a distraction-free setup. Desktop icons are restored
automatically when Visioning exits.<br><br>
<b>Reading timer</b><br>
Counts your current reading session. Use it to pace your breaks (the
20-20-20 rule: every 20 minutes, look 20 feet away for 20 seconds).<br><br>
<b>Tray</b><br>
"Hide to tray" minimises Visioning to the system tray; right-click the
tray icon to restore the dashboard or exit.
"""


# ── Custom Tooltip CheckBox Class ─────────────────────────────────────────────
class TooltipCheckBox(QCheckBox):
    """Displays a floating tooltip instantly on hover."""
    def __init__(self, text, tooltip_text, parent=None):
        super().__init__(text, parent)
        self.tooltip_text = tooltip_text

    def enterEvent(self, event):
        pos = self.mapToGlobal(QPoint(0, self.height() + 2))
        QToolTip.showText(pos, self.tooltip_text, self)
        super().enterEvent(event)

    def leaveEvent(self, event):
        QToolTip.hideText()
        super().leaveEvent(event)


# ── Background Global Hotkey Thread ───────────────────────────────────────────
class HotkeyThread(threading.Thread):
    """Daemon thread: listens for Ctrl+1 / Ctrl+2 global hotkeys."""
    def __init__(self, trigger_callback):
        super().__init__(daemon=True, name="HotkeyThread")
        self.trigger_cb = trigger_callback
        self.thread_id  = 0
        self._stop      = threading.Event()

    def run(self):
        self.thread_id = threading.get_ident()
        ctypes.windll.user32.RegisterHotKey(None, 101, 0x0002, 0x31)  # Ctrl+1
        ctypes.windll.user32.RegisterHotKey(None, 102, 0x0002, 0x32)  # Ctrl+2
        msg = wintypes.MSG()
        while not self._stop.is_set():
            ret = ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret == 0 or ret == -1:
                break
            if msg.message == 0x0312:  # WM_HOTKEY
                self.trigger_cb(msg.wParam)
        ctypes.windll.user32.UnregisterHotKey(None, 101)
        ctypes.windll.user32.UnregisterHotKey(None, 102)

    def stop(self):
        self._stop.set()
        if self.thread_id:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, win32con.WM_QUIT, 0, 0)


# ── Main Dashboard ────────────────────────────────────────────────────────────
class VisioningDashboard(QMainWindow):
    def __init__(self):
        super().__init__()

        self.overlay_mgr              = OverlayManager()
        self._target_custom_values:   dict[int, tuple[int, int, int, int]] = {}
        self._current_alphas:         dict[int, int] = {}
        self._fade_animations:        dict[int, QVariantAnimation] = {}
        self._fading_out_hwnds:       set[int] = set()
        self._full_overlay_hwnd:      int | None = None
        self._reading_elapsed:        int  = 0
        self._reading_running:        bool = False
        self._exiting:                bool = False

        self.init_ui()
        self.setup_tray()

        # Initialise slider displays to defaults
        self.dim_entry.setText(f"{DEFAULT_DIM}%")
        self.warm_entry.setText(f"{DEFAULT_WARM}%")
        self.ruler_width_entry.setText(f"{DEFAULT_RW}px")
        self.ruler_opacity_entry.setText(f"{DEFAULT_RO}%")

        # 50 Hz geometry sync + dead-window GC
        self.track_timer = QTimer(self)
        self.track_timer.timeout.connect(self._on_track_tick)
        self.track_timer.start(20)

        self.reading_tick_timer = QTimer(self)
        self.reading_tick_timer.timeout.connect(self._reading_tick)
        self.reading_tick_timer.start(1000)

        # Restore desktop icons on startup (ensures clean state after crash/forced kill)
        try:
            show_desktop_icons()
        except Exception:
            pass

        # Global hotkey listener
        self.hotkey_thread = HotkeyThread(self._on_hotkey_triggered)
        self.hotkey_thread.start()

        # Read current taskbar autohide state
        try:
            state = get_taskbar_autohide()
            self.autohide_cb.blockSignals(True)
            self.autohide_cb.setChecked(state)
            self.autohide_cb.blockSignals(False)
        except Exception:
            pass

    # ── Hotkeys ───────────────────────────────────────────────────────────────
    def _on_hotkey_triggered(self, hotkey_id: int):
        QTimer.singleShot(0, lambda: self._handle_hotkey(hotkey_id))

    def _handle_hotkey(self, hotkey_id: int):
        # Reserved: Ctrl+1 / Ctrl+2 for future quick-actions
        pass

    # ── Track tick: geometry sync + automatic GC ──────────────────────────────
    def _on_track_tick(self) -> None:
        if self.vf_cb.isChecked() and self._full_overlay_hwnd:
            try:
                if win32gui.IsWindow(self._full_overlay_hwnd):
                    win32gui.SetWindowPos(
                        self._full_overlay_hwnd,
                        win32con.HWND_TOPMOST,
                        0, 0, 0, 0,
                        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
                    )
            except Exception:
                pass
        dead = self.overlay_mgr.track_all()
        for hwnd in dead:
            self.remove_target(hwnd, force_instant=True)
        # GC: purge HWNDs whose Win32 windows are gone
        for hwnd in list(self.overlay_mgr.targets.keys()):
            try:
                if not win32gui.IsWindow(hwnd):
                    self.remove_target(hwnd, force_instant=True)
            except Exception:
                pass

    # ── UI ────────────────────────────────────────────────────────────────────
    def init_ui(self):
        self.setWindowTitle("Visioning - Eye Care")
        self.setMinimumWidth(600)
        self.setWindowFlags(
            Qt.WindowType.WindowCloseButtonHint |
            Qt.WindowType.WindowMinimizeButtonHint |
            Qt.WindowType.WindowMaximizeButtonHint
        )
        # Global stylesheet (OLED black / silver) is applied at app level in main()

        central = QWidget(self)
        central.setObjectName("central")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        # Title
        title = QLabel("Visioning", self); title.setObjectName("title")
        sub   = QLabel("Protect your eyes in low-light conditions.", self)
        sub.setObjectName("subtitle")
        root.addWidget(title)
        root.addWidget(sub)

        # ── Window picker ─────────────────────────────────────────────────────
        choose_lbl = QLabel("Choose windows:", self)
        root.addWidget(choose_lbl)

        pick_row = QHBoxLayout()
        self.window_dropdown = QComboBox(self)
        self.window_dropdown.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.window_dropdown.addItem("— select —", None)

        scan_btn = QPushButton("Detect running apps", self)
        scan_btn.setObjectName("scan_btn")
        scan_btn.clicked.connect(self._detect_running_apps)

        pick_row.addWidget(self.window_dropdown, 1)
        pick_row.addWidget(scan_btn)
        root.addLayout(pick_row)

        self.window_dropdown.currentIndexChanged.connect(self._on_dropdown_selected)

        # ── Active target list ────────────────────────────────────────────────
        self.list_widget = QListWidget(self)
        self.list_widget.setMinimumHeight(130)
        self.list_widget.itemDoubleClicked.connect(self._on_list_double_clicked)
        root.addWidget(self.list_widget)

        # ── Stop / Refresh action row ─────────────────────────────────────────
        action_row = QHBoxLayout()
        action_row.addStretch()

        refresh_btn = QPushButton("⟳  Refresh", self)
        refresh_btn.setObjectName("refresh_btn")
        refresh_btn.clicked.connect(self._refresh_targets)

        self.stop_btn = QPushButton("Stop dimming selected", self)
        self.stop_btn.setObjectName("stop_btn")
        self.stop_btn.clicked.connect(self._stop_dimming_selected)

        action_row.addWidget(refresh_btn)
        action_row.addWidget(self.stop_btn)
        root.addLayout(action_row)

        root.addWidget(self._separator(self))

        # ── Sliders ───────────────────────────────────────────────────────────
        def _slider_row(label: str, lo: int, hi: int, default: int, suffix: str):
            row = QHBoxLayout()
            lbl = QLabel(label, self); lbl.setFixedWidth(145)
            sl  = QSlider(Qt.Orientation.Horizontal, self); sl.setRange(lo, hi); sl.setValue(default)
            ent = QLineEdit(self); ent.setFixedWidth(55); ent.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ent.setText(f"{default}{suffix}")
            row.addWidget(lbl); row.addWidget(sl, 1); row.addWidget(ent)
            return row, sl, ent

        dr, self.dim_slider, self.dim_entry = _slider_row(
            "Dimming intensity:", 0, 80, DEFAULT_DIM, "%")
        wr, self.warm_slider, self.warm_entry = _slider_row(
            "Warm tint filter:", 0, 100, DEFAULT_WARM, "%")

        root.addLayout(dr)
        root.addLayout(wr)

        # ── Focus Mode collapsible panel (Ruler Width + Ruler Opacity) ──────────
        self.focus_panel = QWidget(self)
        self.focus_panel.setObjectName("focus_panel")
        self.focus_panel.setMaximumHeight(0)       # collapsed by default
        self.focus_panel.setMinimumHeight(0)

        fp_layout = QVBoxLayout(self.focus_panel)
        fp_layout.setContentsMargins(12, 8, 12, 8)
        fp_layout.setSpacing(8)

        # Ruler sliders inside the panel
        rwr, self.ruler_width_slider, self.ruler_width_entry = _slider_row(
            "Ruler width:", 20, 500, DEFAULT_RW, "px")
        ror, self.ruler_opacity_slider, self.ruler_opacity_entry = _slider_row(
            "Ruler opacity:", 0, 100, DEFAULT_RO, "%")
        fp_layout.addLayout(rwr)
        fp_layout.addLayout(ror)

        # Disable Focus Mode button inside the panel
        disable_fm_btn = QPushButton("✕  Disable focus mode", self.focus_panel)
        disable_fm_btn.setObjectName("disable_focus_btn")
        disable_fm_btn.clicked.connect(self._disable_focus_mode)
        fp_row = QHBoxLayout()
        fp_row.addStretch()
        fp_row.addWidget(disable_fm_btn)
        fp_layout.addLayout(fp_row)

        root.addWidget(self.focus_panel)

        # QPropertyAnimation on maximumHeight for smooth expand/collapse
        from PyQt6.QtCore import QPropertyAnimation, QEasingCurve
        self._focus_anim = QPropertyAnimation(self.focus_panel, b"maximumHeight")
        self._focus_anim.setDuration(250)
        self._focus_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._focus_active = False

        # Connect slider signals
        self.dim_slider.valueChanged.connect(self._on_dim_slider_changed)
        self.dim_entry.editingFinished.connect(self._on_dim_entry_changed)
        self.warm_slider.valueChanged.connect(self._on_warm_slider_changed)
        self.warm_entry.editingFinished.connect(self._on_warm_entry_changed)
        self.ruler_width_slider.valueChanged.connect(self._on_ruler_width_slider_changed)
        self.ruler_width_entry.editingFinished.connect(self._on_ruler_width_entry_changed)
        self.ruler_opacity_slider.valueChanged.connect(self._on_ruler_opacity_slider_changed)
        self.ruler_opacity_entry.editingFinished.connect(self._on_ruler_opacity_entry_changed)

        root.addWidget(self._separator(self))

        # ── Checkboxes: 3 side-by-side ────────────────────────────────────────
        cb_row = QHBoxLayout()
        self.autohide_cb = TooltipCheckBox(
            "Auto-hide taskbar",
            "Enable to automatically hide the taskbar.",
            self)
        self.autohide_cb.toggled.connect(self._on_autohide_toggled)

        self.chk_icons = TooltipCheckBox(
            "Hide desktop icons",
            "Activate to hide your desktop icons.",
            self)
        self.chk_icons.toggled.connect(self._on_icons_toggled)

        self.vf_cb = TooltipCheckBox(
            "Visioning full",
            "Activate to cover your entire screen with Visioning and stop all individual window dimming.",
            self)
        self.vf_cb.toggled.connect(self._on_visioning_full_toggled)

        cb_row.addWidget(self.autohide_cb, 1)
        cb_row.addWidget(self.chk_icons, 1)
        cb_row.addWidget(self.vf_cb, 1)
        root.addLayout(cb_row)

        root.addWidget(self._separator(self))

        # ── Reading Timer: [label] [00:00:00 digits] [▶ Start] [■ Stop] ───────
        tmr = QHBoxLayout()
        tmr.setContentsMargins(0, 0, 0, 0)
        tmr.setSpacing(10)

        tmr_lbl = QLabel("Reading timer:", self)
        tmr.addWidget(tmr_lbl)

        tmr.addStretch()

        self.timer_display = QLabel("00:00:00", self)
        self.timer_display.setObjectName("timer_label")
        self.timer_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tmr.addWidget(self.timer_display)

        tmr.addStretch()

        self.timer_btn = QPushButton("▶\u2002Start", self)
        self.timer_btn.setObjectName("timer_btn")
        self.timer_btn.clicked.connect(self._on_timer_toggle)
        tmr.addWidget(self.timer_btn)

        self.timer_stop_btn = QPushButton("■\u2002Stop", self)
        self.timer_stop_btn.setObjectName("timer_stop_btn")
        self.timer_stop_btn.clicked.connect(self._on_timer_stop)
        tmr.addWidget(self.timer_stop_btn)

        root.addLayout(tmr)

        root.addStretch()

        # ── Bottom row: Focus Mode (left) | Hide to Tray (right) ─────────────
        br = QHBoxLayout()

        # Load icon for Focus Mode button
        self.focus_btn = QPushButton("Focus mode", self)
        self.focus_btn.setObjectName("focus_btn")
        self.focus_btn.setCheckable(True)
        self.focus_btn.clicked.connect(self._toggle_focus_mode)
        _icon_png = os.path.join(BASE_DIR, "assets", "visioning.png")
        if os.path.exists(_icon_png):
            _pix = QPixmap(_icon_png).scaled(
                20, 20,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.focus_btn.setIcon(QIcon(_pix))
            self.focus_btn.setIconSize(QSize(20, 20))

        br.addWidget(self.focus_btn)
        br.addStretch()

        sig_path = os.path.join(BASE_DIR, "assets", "signature.png")
        if os.path.exists(sig_path):
            sig_lbl = QLabel(self)
            sig_lbl.setPixmap(QPixmap(sig_path).scaledToHeight(
                26, Qt.TransformationMode.SmoothTransformation))
            br.addWidget(sig_lbl)

        br.addStretch()

        faq_btn = QPushButton("FAQ", self)
        faq_btn.setObjectName("faq_btn")
        faq_btn.clicked.connect(self._open_faq)
        br.addWidget(faq_btn)

        hide_btn = QPushButton("Hide to tray", self)
        hide_btn.clicked.connect(self.hide_to_tray)
        br.addWidget(hide_btn)
        root.addLayout(br)

    @staticmethod
    def _separator(parent) -> QWidget:
        w = QWidget(parent); w.setFixedHeight(1)
        w.setStyleSheet("background-color: #3A3A3C;")
        return w

    # ── Tray ──────────────────────────────────────────────────────────────────
    def setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        icon_path = os.path.join(BASE_DIR, "assets", "Visioning.ico")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(BASE_DIR, "assets", "visioning.ico")

        if os.path.exists(icon_path):
            # Load specific size variants (16x16 / 32x32) to prevent scaling distortion in the tray
            icon = QIcon()
            icon.addFile(icon_path, QSize(16, 16))
            icon.addFile(icon_path, QSize(32, 32))
            icon.addFile(icon_path, QSize(48, 48))
            if icon.isNull():
                icon = QIcon(icon_path)
        else:
            pix = QPixmap(32, 32); pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(QBrush(QColor("#C0C0C0"))); p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(4, 4, 24, 24); p.end()
            icon = QIcon(pix)

        self.tray_icon.setIcon(icon)
        self.setWindowIcon(icon)

        # Standard Win32 call protocols to explicitly request small (16x16) and big (32x32) icon formats
        # to prevent scaling distortion and blurriness in the title bar and taskbar/Alt-Tab switcher
        hwnd = int(self.winId())
        try:
            hicon_small = win32gui.LoadImage(
                0,
                icon_path,
                win32con.IMAGE_ICON,
                16, 16,
                win32con.LR_LOADFROMFILE
            )
            hicon_big = win32gui.LoadImage(
                0,
                icon_path,
                win32con.IMAGE_ICON,
                32, 32,
                win32con.LR_LOADFROMFILE
            )
            if hicon_small:
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, hicon_small)
            if hicon_big:
                win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, hicon_big)
        except Exception:
            pass

        menu = QMenu()
        r = QAction("Restore dashboard", self); r.triggered.connect(self.show_dashboard)
        e = QAction("Exit Visioning",    self); e.triggered.connect(self.exit_app)
        menu.addAction(r); menu.addSeparator(); menu.addAction(e)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    # ── Window discovery ──────────────────────────────────────────────────────
    def _detect_running_apps(self) -> None:
        self.window_dropdown.blockSignals(True)
        self.window_dropdown.clear()
        self.window_dropdown.addItem("— select —", None)
        for hwnd, title in list_visible_windows():
            self.window_dropdown.addItem(title, hwnd)
        self.window_dropdown.blockSignals(False)

    def _on_dropdown_selected(self) -> None:
        hwnd = self.window_dropdown.currentData()
        if hwnd and is_window_valid(hwnd):
            self.target_window(hwnd, win32gui.GetWindowText(hwnd))

    # ── Overlay management ────────────────────────────────────────────────────
    def target_window(self, hwnd: int, title: str,
                      dim_val: int = None, warm_val: int = None,
                      rw_val:  int = None, ro_val:   int = None) -> None:
        if not hwnd or hwnd in self.overlay_mgr.targets:
            return
        if dim_val is None:  dim_val  = self.dim_slider.value()
        if warm_val is None: warm_val = self.warm_slider.value()
        if rw_val   is None: rw_val   = self.ruler_width_slider.value()
        if ro_val   is None: ro_val   = self.ruler_opacity_slider.value()

        self._target_custom_values[hwnd] = (dim_val, warm_val, rw_val, ro_val)

        # overlay is created even for minimised windows; track_all() will sync geometry
        overlay = self.overlay_mgr.add_target(hwnd, initial_alpha=0)
        if overlay:
            self._update_list_widget()
            self.apply_target_settings(hwnd)

    def remove_target(self, hwnd: int, force_instant: bool = False) -> None:
        overlay = self.overlay_mgr.targets.get(hwnd)
        if not overlay:
            return

        self._fading_out_hwnds.add(hwnd)
        self._update_list_widget()

        if force_instant:
            if overlay in self._fade_animations:
                self._fade_animations[overlay].stop()
                self._fade_animations.pop(overlay, None)
            self.overlay_mgr.remove_target(hwnd)
            self._current_alphas.pop(overlay, None)
            self._target_custom_values.pop(hwnd, None)
            self._fading_out_hwnds.discard(hwnd)
            self._update_list_widget()
            return

        start_alpha = self._current_alphas.get(overlay, 0)
        if overlay in self._fade_animations:
            anim = self._fade_animations[overlay]
            try:
                start_alpha = anim.currentValue()
            except Exception:
                pass
            anim.stop()

        anim = QVariantAnimation(self)
        anim.setStartValue(start_alpha)
        anim.setEndValue(0)
        anim.setDuration(400)

        def _upd(val):
            vi = int(val)
            self._current_alphas[overlay] = vi
            try:
                if is_window_valid(overlay):
                    win32gui.SetLayeredWindowAttributes(overlay, 0, vi, win32con.LWA_ALPHA)
                    if vi == 0 and win32gui.IsWindowVisible(overlay):
                        win32gui.ShowWindow(overlay, win32con.SW_HIDE)
            except Exception:
                pass

        def _done():
            self.overlay_mgr.remove_target(hwnd)
            self._current_alphas.pop(overlay, None)
            self._fade_animations.pop(overlay, None)
            self._target_custom_values.pop(hwnd, None)
            self._fading_out_hwnds.discard(hwnd)
            self._update_list_widget()

        anim.valueChanged.connect(_upd)
        anim.finished.connect(_done)
        self._fade_animations[overlay] = anim
        anim.start()

    def apply_target_settings(self, hwnd: int) -> None:
        overlay = self.overlay_mgr.targets.get(hwnd)
        if not overlay:
            return
        dim_val, warm_val, rw_val, ro_val = self._target_custom_values.get(
            hwnd, (self.dim_slider.value(), self.warm_slider.value(),
                   self.ruler_width_slider.value(), self.ruler_opacity_slider.value()))

        dim_opacity = dim_val / 100.0
        warm_tint   = warm_val / 100.0
        warm_rgb    = (255, 140, 50)
        self.overlay_mgr.update_overlay_color(hwnd, dim_opacity, warm_tint, warm_rgb)

        max_warm    = warm_tint * 0.5
        alpha_f     = max(dim_opacity, max_warm)
        target_alpha = min(int(alpha_f * 255), 255)
        self.fade_overlay_to(hwnd, target_alpha)
        self.overlay_mgr.update_ruler_settings(rw_val, ro_val)

    def fade_overlay_to(self, target_hwnd: int, target_alpha: int) -> None:
        overlay = self.overlay_mgr.targets.get(target_hwnd)
        if not overlay:
            return
        start_alpha = self._current_alphas.get(overlay, 0)
        if overlay in self._fade_animations:
            anim = self._fade_animations[overlay]
            try:
                start_alpha = anim.currentValue()
            except Exception:
                pass
            anim.stop()

        anim = QVariantAnimation(self)
        anim.setStartValue(start_alpha)
        anim.setEndValue(target_alpha)
        anim.setDuration(400)

        def _upd(val):
            vi = int(val)
            self._current_alphas[overlay] = vi
            try:
                if is_window_valid(overlay):
                    win32gui.SetLayeredWindowAttributes(overlay, 0, vi, win32con.LWA_ALPHA)
                    if vi > 0 and not win32gui.IsWindowVisible(overlay):
                        win32gui.ShowWindow(overlay, win32con.SW_SHOWNOACTIVATE)
                    elif vi == 0 and win32gui.IsWindowVisible(overlay):
                        win32gui.ShowWindow(overlay, win32con.SW_HIDE)
            except Exception:
                pass

        anim.valueChanged.connect(_upd)
        self._fade_animations[overlay] = anim
        anim.start()

    def _update_list_widget(self) -> None:
        self.list_widget.clear()
        for hwnd in self.overlay_mgr.targets:
            if hwnd in self._fading_out_hwnds:
                continue
            try:
                title = win32gui.GetWindowText(hwnd)
                short = title[:35] + "..." if len(title) > 38 else title
                proc  = self.overlay_mgr.process_name_for(hwnd)
                self.list_widget.addItem(f"{short} [{proc}] (HWND: {hwnd})")
            except Exception:
                pass

    def _on_list_double_clicked(self, item) -> None:
        text = item.text()
        if "(HWND: " in text:
            try:
                hwnd = int(text.split("(HWND: ")[1].split(")")[0])
                self.remove_target(hwnd, force_instant=True)
            except Exception:
                pass

    def _stop_dimming_selected(self) -> None:
        for item in self.list_widget.selectedItems():
            self._on_list_double_clicked(item)

    def _stop_dimming_all(self) -> None:
        """Remove every active per-window target overlay."""
        for hwnd in list(self.overlay_mgr.targets.keys()):
            self.remove_target(hwnd, force_instant=True)

    def _refresh_targets(self) -> None:
        """
        System Reset (OVACEN rule):
          1. Reset all slider parameters to ergonomic defaults.
          2. GC sweep: verify all tracked HWNDs still exist, destroy ghost overlays,
             refresh the list widget.
        """
        # ── 1. Reset to ergonomic defaults ───────────────────────────────────
        self.dim_slider.setValue(DEFAULT_DIM)
        self.dim_entry.setText(f"{DEFAULT_DIM}%")
        self.warm_slider.setValue(DEFAULT_WARM)
        self.warm_entry.setText(f"{DEFAULT_WARM}%")
        self.ruler_width_slider.setValue(DEFAULT_RW)
        self.ruler_width_entry.setText(f"{DEFAULT_RW}px")
        self.ruler_opacity_slider.setValue(DEFAULT_RO)
        self.ruler_opacity_entry.setText(f"{DEFAULT_RO}%")
        # Propagate defaults to any active overlays
        self._apply_sliders_to_targets()

        # ── 2. GC sweep of dead window handles ───────────────────────────────
        dead = []
        for hwnd in list(self.overlay_mgr.targets.keys()):
            try:
                if not win32gui.IsWindow(hwnd) or not is_window_valid(hwnd):
                    dead.append(hwnd)
            except Exception:
                dead.append(hwnd)
        for hwnd in dead:
            self.remove_target(hwnd, force_instant=True)
        self._update_list_widget()


    # ── Slider / Entry synchronisation ───────────────────────────────────────
    def _on_dim_slider_changed(self) -> None:
        self.dim_entry.setText(f"{self.dim_slider.value()}%")
        self._apply_sliders_to_targets()

    def _on_dim_entry_changed(self) -> None:
        try:
            v = max(0, min(80, int(self.dim_entry.text().replace("%", "").strip())))
            self.dim_slider.setValue(v)
        except ValueError:
            pass
        self.dim_entry.setText(f"{self.dim_slider.value()}%")

    def _on_warm_slider_changed(self) -> None:
        self.warm_entry.setText(f"{self.warm_slider.value()}%")
        self._apply_sliders_to_targets()

    def _on_warm_entry_changed(self) -> None:
        try:
            v = max(0, min(100, int(self.warm_entry.text().replace("%", "").strip())))
            self.warm_slider.setValue(v)
        except ValueError:
            pass
        self.warm_entry.setText(f"{self.warm_slider.value()}%")

    def _on_ruler_width_slider_changed(self) -> None:
        self.ruler_width_entry.setText(f"{self.ruler_width_slider.value()}px")
        self._apply_sliders_to_targets()

    def _on_ruler_width_entry_changed(self) -> None:
        try:
            v = max(20, min(500, int(self.ruler_width_entry.text().replace("px", "").strip())))
            self.ruler_width_slider.setValue(v)
        except ValueError:
            pass
        self.ruler_width_entry.setText(f"{self.ruler_width_slider.value()}px")

    def _on_ruler_opacity_slider_changed(self) -> None:
        self.ruler_opacity_entry.setText(f"{self.ruler_opacity_slider.value()}%")
        self._apply_sliders_to_targets()

    def _on_ruler_opacity_entry_changed(self) -> None:
        try:
            v = max(0, min(100, int(self.ruler_opacity_entry.text().replace("%", "").strip())))
            self.ruler_opacity_slider.setValue(v)
        except ValueError:
            pass
        self.ruler_opacity_entry.setText(f"{self.ruler_opacity_slider.value()}%")

    def _apply_sliders_to_targets(self) -> None:
        """Push current slider values to all overlays,
        AND update the Visioning Full overlay if active."""
        dim_v  = self.dim_slider.value()
        warm_v = self.warm_slider.value()
        rw_v   = self.ruler_width_slider.value()
        ro_v   = self.ruler_opacity_slider.value()

        # Update per-window overlays
        for hwnd in list(self._target_custom_values.keys()):
            self._target_custom_values[hwnd] = (dim_v, warm_v, rw_v, ro_v)
            self.apply_target_settings(hwnd)

        # Also update global ruler settings on the manager
        self.overlay_mgr.update_ruler_settings(rw_v, ro_v)

        # Real-time update for Visioning Full overlay
        if self.vf_cb.isChecked() and self._full_overlay_hwnd:
            self._update_full_overlay_alpha()

    # ── Taskbar auto-hide ─────────────────────────────────────────────────────
    def _on_autohide_toggled(self, checked: bool) -> None:
        try:
            set_taskbar_autohide(checked)
        except Exception:
            pass

    # ── Desktop icon visibility ───────────────────────────────────────────────
    def _on_icons_toggled(self, checked: bool) -> None:
        try:
            if checked:
                hide_desktop_icons()
            else:
                show_desktop_icons()
        except Exception:
            pass

    # ── Focus Mode (collapsible ruler panel) ──────────────────────────────────
    def _toggle_focus_mode(self, checked: bool) -> None:
        if checked:
            # Expand panel and activate ruler settings
            self._focus_anim.stop()
            self._focus_anim.setStartValue(self.focus_panel.maximumHeight())
            self._focus_anim.setEndValue(_FOCUS_PANEL_HEIGHT)
            self._focus_anim.start()
            self._focus_active = True
            # Apply Focus Mode defaults to ruler sliders
            self.ruler_width_slider.setValue(60)
            self.ruler_opacity_slider.setValue(25)
            self.ruler_width_entry.setText("60px")
            self.ruler_opacity_entry.setText("25%")
            self.overlay_mgr.update_ruler_settings(60, 25)
        else:
            self._disable_focus_mode()

    def _disable_focus_mode(self) -> None:
        """Collapse the Focus Mode panel and reset ruler opacity to 0%."""
        self._focus_anim.stop()
        self._focus_anim.setStartValue(self.focus_panel.maximumHeight())
        self._focus_anim.setEndValue(0)
        self._focus_anim.start()
        self._focus_active = False
        self.focus_btn.setChecked(False)
        # Reset ruler opacity — ensures 0% idle CPU on ruler tracking
        self.ruler_opacity_slider.setValue(0)
        self.ruler_opacity_entry.setText("0%")
        self.overlay_mgr.update_ruler_settings(
            self.ruler_width_slider.value(), 0
        )

    # ── Visioning Full ────────────────────────────────────────────────────────
    def _on_visioning_full_toggled(self, checked: bool) -> None:
        if checked:
            self._stop_dimming_selected()
            self._stop_dimming_all()
            try:
                vx = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
                vy = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
                vw = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
                vh = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)
            except Exception:
                screen = QApplication.primaryScreen().geometry()
                vx, vy, vw, vh = screen.x(), screen.y(), screen.width(), screen.height()
            self._deploy_full_overlay(vx, vy, vw, vh)
        else:
            self._remove_full_overlay()

    def _deploy_full_overlay(self, vx: int, vy: int, vw: int, vh: int) -> None:
        from overlay import _ensure_class, _CLASS_NAME, _fill_colors, _rgb_to_colorref
        _ensure_class()
        hinst = win32gui.GetModuleHandle(None)
        hwnd_full = win32gui.CreateWindowEx(
            win32con.WS_EX_LAYERED
            | win32con.WS_EX_TRANSPARENT
            | win32con.WS_EX_NOACTIVATE
            | win32con.WS_EX_TOOLWINDOW
            | win32con.WS_EX_TOPMOST,
            _CLASS_NAME, "", win32con.WS_POPUP,
            vx, vy, vw, vh,
            0, 0, hinst, None,
        )
        if hwnd_full:
            self._full_overlay_hwnd = hwnd_full
            _fill_colors[hwnd_full] = 0
            try:
                win32gui.SetWindowPos(
                    hwnd_full, win32con.HWND_TOPMOST,
                    vx, vy, vw, vh,
                    win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW
                )
            except Exception:
                pass
            self._update_full_overlay_alpha()

    def _update_full_overlay_alpha(self) -> None:
        """Recompute and apply colour/alpha on the full-screen overlay from current sliders."""
        from overlay import _fill_colors, _rgb_to_colorref
        hwnd = self._full_overlay_hwnd
        if not hwnd:
            return
        dim_opacity = self.dim_slider.value() / 100.0
        warm_tint   = self.warm_slider.value() / 100.0
        max_warm    = warm_tint * 0.5
        alpha_f     = max(dim_opacity, max_warm)
        alpha       = min(int(alpha_f * 255), 255)
        if alpha_f > 0:
            ratio   = max_warm / alpha_f
            r = int(255 * ratio); g = int(140 * ratio); b = int(50 * ratio)
            _fill_colors[hwnd] = _rgb_to_colorref(r, g, b)
        else:
            _fill_colors[hwnd] = 0
        try:
            win32gui.InvalidateRect(hwnd, None, True)
            win32gui.SetLayeredWindowAttributes(hwnd, 0, alpha, win32con.LWA_ALPHA)
            if alpha > 0:
                if not win32gui.IsWindowVisible(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            elif win32gui.IsWindowVisible(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
            win32gui.UpdateWindow(hwnd)
            QApplication.processEvents()
        except Exception:
            pass

    def _remove_full_overlay(self) -> None:
        from overlay import _fill_colors
        hwnd = self._full_overlay_hwnd
        if hwnd:
            _fill_colors.pop(hwnd, None)
            try:
                win32gui.DestroyWindow(hwnd)
            except Exception:
                pass
            self._full_overlay_hwnd = None

    # ── Reading Timer ─────────────────────────────────────────────────────────
    def _on_timer_toggle(self) -> None:
        """Toggle between Start and Pause states."""
        self._reading_running = not self._reading_running
        self.timer_btn.setText("⏸\u2002Pause" if self._reading_running else "▶\u2002Start")

    def _on_timer_stop(self) -> None:
        """Stop and reset the reading timer to 00:00:00."""
        self._reading_running = False
        self._reading_elapsed = 0
        self.timer_btn.setText("▶\u2002Start")
        self.timer_display.setText("00:00:00")

    def _reading_tick(self) -> None:
        if not self._reading_running:
            return
        self._reading_elapsed += 1
        h = self._reading_elapsed // 3600
        m = (self._reading_elapsed % 3600) // 60
        s = self._reading_elapsed % 60
        self.timer_display.setText(f"{h:02d}:{m:02d}:{s:02d}")

    # ── FAQ ───────────────────────────────────────────────────────────────────
    def _open_faq(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("FAQ — How Visioning works")
        dlg.setModal(True)
        dlg.setStyleSheet("QDialog { background-color: #000000; }")
        dlg.resize(620, 540)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 16, 16, 12)

        scroll = QScrollArea(dlg)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; }")
        body = QLabel(FAQ_TEXT)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setContentsMargins(4, 4, 4, 4)
        scroll.setWidget(body)
        lay.addWidget(scroll)

        row = QHBoxLayout()
        row.addStretch()
        close_btn = QPushButton("Close", dlg)
        close_btn.clicked.connect(dlg.accept)
        row.addWidget(close_btn)
        lay.addLayout(row)

        dlg.exec()

    # ── Tray / Lifetime ───────────────────────────────────────────────────────
    def show_dashboard(self) -> None:
        self.showNormal(); self.activateWindow()

    def hide_to_tray(self) -> None:
        self.hide()
        self.tray_icon.showMessage(
            "Visioning active",
            "Application minimised to the system tray.",
            QSystemTrayIcon.MessageIcon.Information, 2000
        )

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.show_dashboard()

    def closeEvent(self, event) -> None:
        if not self._exiting and self.tray_icon.isVisible():
            self.hide_to_tray()
            event.ignore()
        else:
            event.accept()
            QApplication.quit()

    def exit_app(self) -> None:
        if self._exiting:
            return
        self._exiting = True
        self._remove_full_overlay()
        # Restore desktop icons before exit if they were hidden
        try:
            show_desktop_icons()
        except Exception:
            pass
        self.hotkey_thread.stop()
        self.track_timer.stop()
        self.reading_tick_timer.stop()
        self.overlay_mgr.cleanup()
        self.tray_icon.hide()
        self.close()


# ── Single-instance guard key (named pipe) ────────────────────────────────────
SINGLE_INSTANCE_KEY = "Visioning.SingleInstance"


def main():
    # If an instance is already running (e.g. hidden in the tray), wake it up
    # and exit instead of launching a second copy.
    probe = QLocalSocket()
    probe.connectToServer(SINGLE_INSTANCE_KEY)
    if probe.waitForConnected(500):
        probe.write(b"activate")
        probe.flush()
        probe.waitForBytesWritten(500)
        return
    probe.abort()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    app.setFont(QFont("Segoe UI", 10))

    dashboard = VisioningDashboard()
    dashboard.show()

    # Become the primary instance; new launches connect here and ask to be shown.
    server = QLocalServer()
    server.listen(SINGLE_INSTANCE_KEY)
    server.newConnection.connect(lambda: dashboard.show_dashboard())

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
