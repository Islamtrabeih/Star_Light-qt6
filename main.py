"""Star-Light main entrypoint — theme-matched Splash Screen + SHA-256 check -> MainWindow + Startup Events."""

from __future__ import annotations

import os
import sys
from PyQt6 import QtGui, QtWidgets

from ui.GUI import Ui_MainWindow, launch_main_window
from ui.splash import SplashScreen


def main() -> int:
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)

    app = QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    app.setApplicationName("Star-Light")
    app.setWindowIcon(QtGui.QIcon(os.path.join(project_root, "paints/star.png")))
    style_name, font_family, font_size = Ui_MainWindow.app_theme()
    app.setStyle(style_name)
    app.setFont(QtGui.QFont(font_family, int(font_size)))

    state: dict = {"window": None, "ui": None}
    splash = SplashScreen(project_root)

    def _start_main():
        splash.close()
        splash.deleteLater()
        win, ui_ctrl = launch_main_window(show_events_popup=True)
        state["window"] = win
        state["ui"] = ui_ctrl

    splash.finished_ok.connect(_start_main)
    splash.aborted.connect(lambda: app.exit(1))
    splash.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
