"""Show a code full screen on one output, so a person can confirm it is the Edge.

    identify.py --connector DP-3 --code 417 [--hint TEXT] [--timeout SECONDS]

Run with the Python that runs the Edge Dash kiosk, which has PySide6. It
places the window the way the kiosk places itself: the screen whose name is
the connector, then full screen there.

On stdout, one line each, for the installer:

    shown NAME        the window is on NAME (checked after it appeared)
    elsewhere NAME    the compositor put it on NAME instead; exits 4
    missing           no screen by that name; exits 3
    typing DIGITS     what is typed into the window itself so far, after every
                      key that changes it; nothing after "typing" once it is empty
    typed CODE        the same, after Enter
    cancelled         Escape in the window; exits 5

A full-screen window may take the keyboard from the terminal, so digits
typed into the window count too: the installer compares them.

Its input is a pipe from the installer, which may not be its parent (see
edge_setup.confirm()); it quits when that pipe closes.
"""

import argparse
import os
import sys

from PySide6.QtCore import QSocketNotifier, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QRasterWindow

#: How long after showing the window to ask which screen it is on. Qt learns
#: that from the compositor once the surface is mapped.
SETTLE_MS = 800
#: How often to look whether the window is full screen, and ask again if not.
FULL_SCREEN_MS = 150
#: What to do with the code, when an install from a terminal asks for it.
HINT = ("If this is your Xeneon Edge, type this code and press Enter, here or in the\n"
        "installer's terminal. This screen then becomes the dashboard device. "
        "Escape cancels.")


def say(line):
    print(line, flush=True)


class CodeWindow(QRasterWindow):
    def __init__(self, code, hint=HINT):
        super().__init__()
        self.code, self.hint = code, hint
        self.typed = ""
        # Hyprland puts the pointer in the middle of the Edge when the window
        # opens there, on top of the code.
        self.setCursor(Qt.CursorShape.BlankCursor)

    def paintEvent(self, _event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#000000"))
        p.setPen(QColor("#ffffff"))
        big = QFont()
        big.setPixelSize(int(min(h * 0.55, w * 0.25)))
        big.setBold(True)
        p.setFont(big)
        p.drawText(0, 0, w, int(h * 0.72), Qt.AlignmentFlag.AlignCenter, self.code)
        small = QFont()
        small.setPixelSize(max(14, int(min(h, w) * 0.05)))
        p.setFont(small)
        p.setPen(QColor("#bbbbbb"))
        p.drawText(0, int(h * 0.70), w, int(h * 0.28),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   self.hint)
        p.end()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            say("cancelled")
            QGuiApplication.exit(5)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.typed:
                say(f"typed {self.typed}")
                self.typed = ""
        elif key == Qt.Key.Key_Backspace and self.typed:
            self.typed = self.typed[:-1]
            say(f"typing {self.typed}".rstrip())
        elif event.text().isdigit():
            self.typed += event.text()
            say(f"typing {self.typed}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--connector", required=True)
    parser.add_argument("--code", required=True)
    parser.add_argument("--hint", default=HINT)
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()

    app = QGuiApplication(sys.argv[:1])
    screen = next((s for s in app.screens() if s.name() == args.connector), None)
    if screen is None:
        say("missing")
        return 3

    window = CodeWindow(args.code, args.hint)
    window.setTitle("Edge device setup")
    window.setScreen(screen)
    window.setGeometry(screen.geometry())
    window.showFullScreen()

    # Hyprland opens a window without the focus and as a tile while a panel
    # has the keyboard, and the desktop's password window, just answered, is
    # one that may still be fading out. Asked again, it makes it full screen.
    def keep_full_screen():
        if window.isExposed() and not window.windowStates() & Qt.WindowState.WindowFullScreen:
            window.showFullScreen()

    full_screen = QTimer()
    full_screen.timeout.connect(keep_full_screen)
    full_screen.start(FULL_SCREEN_MS)

    def check():
        # A compositor is free to ignore the requested output; the person
        # must not confirm a code that showed on another screen.
        landed = window.screen().name() if window.screen() else ""
        if landed != args.connector:
            say(f"elsewhere {landed or 'unknown'}")
            app.exit(4)
            return
        say(f"shown {landed}")

    QTimer.singleShot(SETTLE_MS, check)
    QTimer.singleShot(int(args.timeout * 1000), lambda: app.exit(0))

    if not sys.stdin.isatty():
        def stdin_ready():
            try:
                if not os.read(sys.stdin.fileno(), 4096):
                    app.exit(0)
            except OSError:
                app.exit(0)

        notifier = QSocketNotifier(sys.stdin.fileno(), QSocketNotifier.Type.Read)
        notifier.activated.connect(stdin_ready)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
