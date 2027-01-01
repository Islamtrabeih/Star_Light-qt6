"""Main Star-Light PyQt6 application window with embedded PyQtGraph tabs, Live Satellite & Events dialog."""

from __future__ import annotations

import configparser
import csv
import os
import subprocess
import sys
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets

import atmosphere.composition
import methods.load
import ui.about
import ui.astro_events
import ui.creators
import ui.manual_viewer
import ui.preferences
import ui.wizard
from methods.live_satellite import LiveSatelliteView
from methods.notifier import cleanup_notifications
from ui.atmosphere_ui import EarthAtmosphere
from ui.image_ui import ImageProcess
from ui.orbit_ui import OrbitalMotion
from ui.solar_ui import SolarActivity


class Ui_MainWindow:
    """Main window frame, menubar, theme management, and tab layout."""

    def setupUi(self, MainWindow: QtWidgets.QMainWindow):
        self.MainWindow = MainWindow
        MainWindow.setWindowTitle("Star-Light")
        MainWindow.resize(1380, 840)
        MainWindow.setMinimumSize(QtCore.QSize(1020, 640))
        MainWindow.setWindowIcon(QtGui.QIcon("paints/star.png"))
        app_inst = QtWidgets.QApplication.instance()
        if app_inst is not None:
            app_inst.setWindowIcon(QtGui.QIcon("paints/star.png"))

        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.gridLayout = QtWidgets.QGridLayout(self.centralwidget)
        self.gridLayout.setContentsMargins(2, 2, 2, 2)

        self.Main_tabs = QtWidgets.QTabWidget(self.centralwidget)
        self.Main_tabs.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        self.Main_tabs.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.Main_tabs.setTabPosition(QtWidgets.QTabWidget.TabPosition.West)
        self.Main_tabs.setMovable(True)
        self.Main_tabs.setDocumentMode(False)
        self.Main_tabs.setIconSize(QtCore.QSize(18, 18))

        self.menu_bar(MainWindow)
        self.gridLayout.addWidget(self.Main_tabs, 0, 0, 1, 1)
        MainWindow.setCentralWidget(self.centralwidget)

        self.config = configparser.ConfigParser()
        self.config.read("ui/conf.ini")
        is_dark = self.config["Config1"].get("darkmode", "True") == "True"
        self.changeskin("dark" if is_dark else "light")

        # Main Application Tabs
        self.tab1 = EarthAtmosphere()
        self.tab2 = SolarActivity()
        self.tab3 = OrbitalMotion()
        self.tab_live = LiveSatelliteView(dark=is_dark)
        self.tab4 = ImageProcess()

        self.atm_tab = self.Main_tabs.addTab(self.tab1, "Atmosphere")
        self.Main_tabs.setTabIcon(self.atm_tab, QtGui.QIcon("paints/tabs/Atmosphere.png"))

        self.solar_tab = self.Main_tabs.addTab(self.tab2, "Solar Activity")
        self.Main_tabs.setTabIcon(self.solar_tab, QtGui.QIcon("paints/tabs/Solar.png"))

        self.orbit_tab = self.Main_tabs.addTab(self.tab3, "Orbit")
        self.Main_tabs.setTabIcon(self.orbit_tab, QtGui.QIcon("paints/tabs/Orbit.png"))

        self.live_tab = self.Main_tabs.addTab(self.tab_live, "Live Satellite")
        self.Main_tabs.setTabIcon(self.live_tab, QtGui.QIcon("paints/tabs/Orbit.png"))

        self.img_tab = self.Main_tabs.addTab(self.tab4, "Image Processing")
        self.Main_tabs.setTabIcon(self.img_tab, QtGui.QIcon("paints/tabs/Image.png"))

        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def menu_bar(self, MainWindow: QtWidgets.QMainWindow):
        self.menubar = QtWidgets.QMenuBar(MainWindow)
        self.menuFile = QtWidgets.QMenu("File", self.menubar)
        self.menuSave_As = QtWidgets.QMenu("Save as ...", self.menuFile)
        self.menuPrint = QtWidgets.QMenu("Export", self.menuFile)
        self.menuEdit = QtWidgets.QMenu("Edit", self.menubar)
        self.menuHelp = QtWidgets.QMenu("Help", self.menubar)
        self.menuAbout = QtWidgets.QMenu("About", self.menubar)

        self.actionNew = QtGui.QAction(QtGui.QIcon("paints/menubar/project.png"), "Project", MainWindow)
        self.actionNew.triggered.connect(self.project)
        self.menuFile.addAction(self.actionNew)

        self.actionTXT_File = QtGui.QAction(QtGui.QIcon("paints/menubar/save.png"), "TXT File", MainWindow)
        self.actionTXT_File.triggered.connect(lambda: self.save_txtcsv("txt"))
        self.menuSave_As.addAction(self.actionTXT_File)

        self.actionCSV_File = QtGui.QAction(QtGui.QIcon("paints/menubar/save.png"), "CSV File", MainWindow)
        self.actionCSV_File.triggered.connect(lambda: self.save_txtcsv("csv"))
        self.menuSave_As.addAction(self.actionCSV_File)

        self.actionGraph = QtGui.QAction(QtGui.QIcon("paints/menubar/print.png"), "Graph (PNG)", MainWindow)
        self.actionGraph.triggered.connect(self.export_active_graph)
        self.menuPrint.addAction(self.actionGraph)

        self.menuFile.addAction(self.menuSave_As.menuAction())
        self.menuFile.addAction(self.menuPrint.menuAction())

        self.actionRestart = QtGui.QAction(QtGui.QIcon("paints/menubar/restart.png"), "Restart", MainWindow)
        self.actionRestart.triggered.connect(lambda: self.quit_app("restart"))
        self.menuFile.addAction(self.actionRestart)

        self.actionQuit = QtGui.QAction(QtGui.QIcon("paints/menubar/quit.png"), "Quit", MainWindow)
        self.actionQuit.triggered.connect(lambda: self.quit_app("exit"))
        self.menuFile.addAction(self.actionQuit)

        self.actionPreferences = QtGui.QAction(QtGui.QIcon("paints/menubar/preferences.png"), "Preferences...", MainWindow)
        self.actionPreferences.triggered.connect(lambda: self.menu_calls("preferences"))
        self.menuEdit.addAction(self.actionPreferences)

        self.actionCash = QtGui.QAction(QtGui.QIcon("paints/menubar/cash.png"), "Clear Cache", MainWindow)
        self.actionCash.triggered.connect(self.clear_all_caches)
        self.menuEdit.addAction(self.actionCash)

        self.actionAstroEvents = QtGui.QAction(QtGui.QIcon("paints/menubar/about.png"), "Monthly Astronomical Events", MainWindow)
        self.actionAstroEvents.triggered.connect(self.show_astro_events)
        self.menuHelp.addAction(self.actionAstroEvents)

        self.actionIntegrity = QtGui.QAction(QtGui.QIcon("paints/menubar/about.png"), "Verify Project Checksums", MainWindow)
        self.actionIntegrity.triggered.connect(self.verify_project_checksums)
        self.menuHelp.addAction(self.actionIntegrity)

        self.actionUser_Manual = QtGui.QAction(QtGui.QIcon("paints/menubar/manual.png"), "User Manual", MainWindow)
        self.actionUser_Manual.triggered.connect(self.help_index)
        self.menuHelp.addAction(self.actionUser_Manual)

        self.actionAbout_Star_Light = QtGui.QAction(QtGui.QIcon("paints/menubar/about.png"), "About Star_Light", MainWindow)
        self.actionAbout_Star_Light.triggered.connect(lambda: self.menu_calls("about"))
        self.menuAbout.addAction(self.actionAbout_Star_Light)

        self.actionAbout_Creator = QtGui.QAction(QtGui.QIcon("paints/menubar/about.png"), "About Creators", MainWindow)
        self.actionAbout_Creator.triggered.connect(lambda: self.menu_calls("creators"))
        self.menuAbout.addAction(self.actionAbout_Creator)

        self.menubar.addAction(self.menuFile.menuAction())
        self.menubar.addAction(self.menuEdit.menuAction())
        self.menubar.addAction(self.menuHelp.menuAction())
        self.menubar.addAction(self.menuAbout.menuAction())
        MainWindow.setMenuBar(self.menubar)

    def show_astro_events(self):
        self._events_dlg = ui.astro_events.AstroEventsDialog(self.MainWindow)
        self._events_dlg.show()

    def project(self):
        self.wizard_ = ui.wizard.MagicWizard()
        self.wizard_.show()

    def export_active_graph(self):
        idx = self.Main_tabs.currentIndex()
        if idx == 0 and self.tab1.current_graph is not None and hasattr(self.tab1.current_graph, "_export_dialog"):
            self.tab1.current_graph._export_dialog()
        elif idx == 1 and self.tab2.current_graph is not None and hasattr(self.tab2.current_graph, "_export_dialog"):
            self.tab2.current_graph._export_dialog()
        elif idx == 2 and self.tab3.current_graph is not None and hasattr(self.tab3.current_graph, "_export_dialog"):
            self.tab3.current_graph._export_dialog()
        elif idx == 3:
            self.tab_live._export_snapshot()
        elif idx == 4 and self.tab4.current_graph is not None and hasattr(self.tab4.current_graph, "_export_dialog"):
            self.tab4.current_graph._export_dialog()
        else:
            QtWidgets.QMessageBox.information(
                self.MainWindow, "Export Graph", "Please plot a graph in the current tab first."
            )

    def clear_all_caches(self):
        self.tab1.clear_cache()
        self.tab2.clear_cache()
        methods.load.clear_data_cache()
        atmosphere.composition.clear_composition_cache()
        QtWidgets.QMessageBox.information(self.MainWindow, "Cache Cleared", "All calculation and file caches cleared.")

    def verify_project_checksums(self):
        from methods.integrity import verify_manifest

        report = verify_manifest(os.getcwd())
        if report["ok"]:
            QtWidgets.QMessageBox.information(
                self.MainWindow,
                "Integrity Check Passed",
                f"All {report['verified']} project files passed SHA-256 checksum verification.",
            )
        else:
            lines = []
            if report["missing"]:
                lines.append("Missing files:\n  - " + "\n  - ".join(report["missing"][:15]))
            if report["modified"]:
                lines.append("Modified files:\n  - " + "\n  - ".join(report["modified"][:15]))
            if report["errors"]:
                lines.append("Errors:\n  - " + "\n  - ".join(report["errors"][:10]))
            QtWidgets.QMessageBox.warning(
                self.MainWindow,
                "Checksum Verification Warning",
                "\n\n".join(lines) or "Checksum mismatch detected.",
            )

    def save_txtcsv(self, fmt: str):
        idx = self.Main_tabs.currentIndex()
        if idx == 0:
            default_name = f"{self.tab1.atmo_prop_ls.currentText()}_{self.tab1.height.value()}km.{fmt}"
            table = self.tab1.tableWidget
        elif idx == 1:
            default_name = f"{self.tab2.solar_prop_ls.currentText()}.{fmt}"
            table = self.tab2.solartable
        else:
            QtWidgets.QMessageBox.warning(
                self.MainWindow, "Save Data", "Save as TXT/CSV is available for Atmosphere and Solar tabs."
            )
            return

        if table.columnCount() == 0:
            QtWidgets.QMessageBox.information(self.MainWindow, "Save Data", "Calculate results first before saving.")
            return

        file_filter = "CSV Files (*.csv)" if fmt == "csv" else "Text Files (*.txt)"
        save_path, _ = QtWidgets.QFileDialog.getSaveFileName(self.MainWindow, "Save File", default_name, file_filter)
        if not save_path:
            return

        with open(save_path, "w", encoding="utf-8", newline="") as stream:
            if fmt == "csv":
                writer = csv.writer(stream)
                for col in range(table.columnCount()):
                    item0 = table.item(0, col)
                    item1 = table.item(1, col)
                    writer.writerow([item0.text() if item0 else "", item1.text() if item1 else ""])
            else:
                for col in range(table.columnCount()):
                    item0 = table.item(0, col)
                    item1 = table.item(1, col)
                    stream.write(f"{item0.text() if item0 else ''}  -  {item1.text() if item1 else ''}\n")

    def cleanup(self):
        """Stop all timers, animations, background threads, tray icons, and child windows cleanly."""
        # 1. Stop Live Satellite and any active Orbit propagation timer
        if hasattr(self, "tab_live") and self.tab_live is not None:
            self.tab_live.stop_animation()
        if hasattr(self, "tab3") and getattr(self.tab3, "current_graph", None) is not None:
            if hasattr(self.tab3.current_graph, "stop_animation"):
                self.tab3.current_graph.stop_animation()

        # 2. Stop any running QThread workers cleanly
        for owner in (
            getattr(self, "tab1", None),
            getattr(self, "tab2", None),
            getattr(self, "tab3", None),
            getattr(self, "_events_dlg", None),
        ):
            worker = getattr(owner, "_worker", None) if owner is not None else None
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                worker.quit()
                if not worker.wait(1500):
                    worker.terminate()
                    worker.wait(500)

        # 3. Close any auxiliary dialogs/windows
        for attr in ("_events_dlg", "_manual_dlg", "Form", "wizard_"):
            win = getattr(self, attr, None)
            if win is not None:
                try:
                    win.close()
                except RuntimeError:
                    pass
                setattr(self, attr, None)

        # 4. Hide/destroy system tray icon & toasts so Qt exits cleanly
        cleanup_notifications()

    def quit_app(self, action: str):
        self.cleanup()
        app_inst = QtWidgets.QApplication.instance()
        if action == "restart":
            if app_inst is not None:
                app_inst.quit()
            os.execl(sys.executable, sys.executable, *sys.argv)
        else:
            if app_inst is not None:
                app_inst.quit()
            sys.exit(0)

    def menu_calls(self, dialog_type: str):
        self.Form = QtWidgets.QWidget()
        if dialog_type == "preferences":
            self.ui = ui.preferences.Ui_Form()
            self.ui.toggle_submitter.connect(self.changeskin)
            self.ui.styles_submitter.connect(self.app_styles)
            self.ui.qtfont_submitter.connect(self.app_fonts)
            self.ui.szfont_submitter.connect(self.app_font_size)
            self.ui.config_applied.connect(self._on_config_applied)
        elif dialog_type == "about":
            self.ui = ui.about.Ui_Form()
        elif dialog_type == "creators":
            self.ui = ui.creators.Ui_Form()
        self.ui.setupUi(self.Form)
        self.Form.show()

    def _on_config_applied(self):
        self.tab1.apply_method_from_config()
        self.tab2.apply_method_from_config()

    def help_index(self):
        self._manual_dlg = ui.manual_viewer.ManualDialog(self.MainWindow)
        self._manual_dlg.show()

    def changeskin(self, mode: str):
        app_inst = QtWidgets.QApplication.instance()
        if app_inst is None:
            return
        if mode == "dark":
            palette = QtGui.QPalette()
            palette.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(7, 8, 10))
            palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtCore.Qt.GlobalColor.white)
            palette.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor(22, 22, 22))
            palette.setColor(QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor(35, 37, 37))
            palette.setColor(QtGui.QPalette.ColorRole.ToolTipBase, QtGui.QColor(20, 26, 36))
            palette.setColor(QtGui.QPalette.ColorRole.ToolTipText, QtCore.Qt.GlobalColor.white)
            palette.setColor(QtGui.QPalette.ColorRole.Text, QtCore.Qt.GlobalColor.white)
            palette.setColor(QtGui.QPalette.ColorRole.Button, QtGui.QColor(22, 22, 22))
            palette.setColor(QtGui.QPalette.ColorRole.ButtonText, QtCore.Qt.GlobalColor.white)
            palette.setColor(QtGui.QPalette.ColorRole.BrightText, QtCore.Qt.GlobalColor.red)
            palette.setColor(QtGui.QPalette.ColorRole.Highlight, QtGui.QColor(237, 110, 160))
            palette.setColor(QtGui.QPalette.ColorRole.HighlightedText, QtCore.Qt.GlobalColor.white)
            app_inst.setPalette(palette)
            qss_path = Path("ui/dark.qss")
            if qss_path.exists():
                app_inst.setStyleSheet(qss_path.read_text(encoding="utf-8"))
            if hasattr(self, "tab_live"):
                self.tab_live.set_theme(True)
            if hasattr(self, "tab4"):
                self.tab4.set_theme(True)
        elif mode == "light":
            palette = QtGui.QPalette()
            palette.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(245, 247, 250))
            palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor(15, 23, 42))
            palette.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor(255, 255, 255))
            palette.setColor(QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor(238, 242, 246))
            palette.setColor(QtGui.QPalette.ColorRole.ToolTipBase, QtCore.Qt.GlobalColor.white)
            palette.setColor(QtGui.QPalette.ColorRole.ToolTipText, QtGui.QColor(15, 23, 42))
            palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor(15, 23, 42))
            palette.setColor(QtGui.QPalette.ColorRole.Button, QtGui.QColor(255, 255, 255))
            palette.setColor(QtGui.QPalette.ColorRole.ButtonText, QtGui.QColor(15, 23, 42))
            palette.setColor(QtGui.QPalette.ColorRole.BrightText, QtCore.Qt.GlobalColor.red)
            palette.setColor(QtGui.QPalette.ColorRole.Highlight, QtGui.QColor(237, 110, 160))
            palette.setColor(QtGui.QPalette.ColorRole.HighlightedText, QtCore.Qt.GlobalColor.white)
            app_inst.setPalette(palette)
            qss_path = Path("ui/light.qss")
            if qss_path.exists():
                app_inst.setStyleSheet(qss_path.read_text(encoding="utf-8"))
            if hasattr(self, "tab_live"):
                self.tab_live.set_theme(False)
            if hasattr(self, "tab4"):
                self.tab4.set_theme(False)

    @staticmethod
    def app_theme() -> tuple[str, str, str]:
        cfg = configparser.ConfigParser()
        cfg.read("ui/conf.ini")
        return (
            cfg["Config1"].get("theme", "Fusion"),
            cfg["Config1"].get("font", "Noto Sans Display"),
            cfg["Config1"].get("fontsize", "10"),
        )

    def app_styles(self, style_name: str):
        app_inst = QtWidgets.QApplication.instance()
        if app_inst is not None and style_name in ("Breeze", "Oxygen", "Fusion", "Windows"):
            app_inst.setStyle(style_name)

    def app_fonts(self, family: str):
        app_inst = QtWidgets.QApplication.instance()
        if app_inst is not None:
            size = int(self.app_theme()[2])
            app_inst.setFont(QtGui.QFont(family, size))

    def app_font_size(self, size: int):
        app_inst = QtWidgets.QApplication.instance()
        if app_inst is not None:
            family = self.app_theme()[1]
            app_inst.setFont(QtGui.QFont(family, int(size)))


class _StarLightMainWindow(QtWidgets.QMainWindow):
    """Main window subclass that stops timers, workers, and tray icons cleanly on close."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ui_ctrl: Ui_MainWindow | None = None

    def closeEvent(self, event: QtGui.QCloseEvent):
        if self._ui_ctrl is not None:
            self._ui_ctrl.cleanup()
        super().closeEvent(event)
        app_inst = QtWidgets.QApplication.instance()
        if app_inst is not None:
            app_inst.quit()


def launch_main_window(show_events_popup: bool = True) -> tuple[QtWidgets.QMainWindow, Ui_MainWindow]:
    """Create and show the Star-Light main window inside an existing QApplication."""
    window = _StarLightMainWindow()
    ui_ctrl = Ui_MainWindow()
    ui_ctrl.setupUi(window)
    window._ui_ctrl = ui_ctrl
    app_inst = QtWidgets.QApplication.instance()
    if app_inst is not None:
        app_inst.aboutToQuit.connect(ui_ctrl.cleanup)
    window.show()
    if show_events_popup:
        QtCore.QTimer.singleShot(350, ui_ctrl.show_astro_events)
    return window, ui_ctrl


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    app.setWindowIcon(QtGui.QIcon("paints/star.png"))
    style_name, font_family, font_size = Ui_MainWindow.app_theme()
    app.setStyle(style_name)
    app.setFont(QtGui.QFont(font_family, int(font_size)))
    _win, _ui = launch_main_window(show_events_popup=True)
    sys.exit(app.exec())
