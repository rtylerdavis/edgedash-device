"""The test picture edge_probe.py shows on the Edge, inside cage.

    probe_screen.py NUMBER

Run with the Python that runs the Edge Dash kiosk. It draws with Qt Quick, as
the kiosk does, so the same graphics path is tried. On stdout, one line each:

    frame        the first frame was handed to the compositor
    tap X Y      a tap, in pixels
"""

import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

QML = b"""
import QtQuick
import QtQuick.Window

Window {
    id: win
    property string number: ""
    property int taps: 0
    signal tapped(real x, real y)
    visible: false
    color: "#0b2a4a"
    Row {
        anchors.centerIn: parent
        spacing: win.width * 0.08
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: win.number
            color: "white"
            font.pixelSize: win.height * 0.6
            font.bold: true
        }
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: win.height * 0.6; height: width; radius: width / 2
            color: win.taps > 0 ? "#2e9e5b" : "#c8552d"
            Text {
                anchors.centerIn: parent
                text: win.taps > 0 ? "OK" : "TAP"
                color: "white"
                font.pixelSize: parent.height * 0.3
                font.bold: true
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        onPressed: (mouse) => { win.taps += 1; win.tapped(mouse.x, mouse.y) }
    }
}
"""

#: Never left on screen for good, should the probe go away.
LIFETIME_MS = 240_000


def say(line):
    print(line, flush=True)


def main():
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"number": sys.argv[1]})
    engine.loadData(QML)
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    seen = []

    def frame():
        if not seen:
            seen.append(True)
            say("frame")

    # From the render thread, so queued onto this one.
    window.frameSwapped.connect(frame, Qt.ConnectionType.QueuedConnection)
    window.tapped.connect(lambda x, y: say(f"tap {x:.0f} {y:.0f}"))
    # Mapped first, full screen after: cage 0.2 (Ubuntu 26.04) aborts when a
    # window asks for full screen before its first commit, as the kiosk
    # found (testing/REPORT-gnome-install.md, 1).
    window.show()
    QTimer.singleShot(0, window.showFullScreen)
    QTimer.singleShot(LIFETIME_MS, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
