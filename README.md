# Visioning

Eye-care overlay for Windows. Dim and warm-tint your windows to reduce
screen brightness and blue light, easing eye strain in low-light rooms.

## Features

- Per-window dimming / warm-tint overlays (pure Win32 layered windows, click-through, no Qt widgets)
- **Visioning full**: one overlay covering the entire screen
- **Focus mode**: cursor-following reading slit that dims the area above and below it
- Reading timer to pace breaks (20-20-20 rule)
- Taskbar auto-hide and desktop-icon toggles
- System tray with hide/restore, single-instance guard (relaunching focuses the running instance)
- FAQ dialog explaining every feature
- OLED-black / silver UI with system fonts (no bundled fonts)

## Requirements

Windows 10/11. Python 3.10+ only when building from source.

## Run

- Pre-built binary: download `Visioning.exe` from the releases.
- From source:

```bash
pip install -r requirements.txt
python app.py
```

## Build

```bash
pip install pyinstaller
pyinstaller Visioning.spec --noconfirm
```

Output: `dist/Visioning.exe` (one-file, windowed, no console).