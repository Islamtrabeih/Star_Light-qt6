"""Application Preferences dialog (PyQt6) with LSTM forecasting option."""

from __future__ import annotations

import configparser
import webbrowser
from PyQt6 import QtCore, QtGui, QtWidgets


class Ui_Form(QtCore.QObject):
    toggle_submitter = QtCore.pyqtSignal(str)
    styles_submitter = QtCore.pyqtSignal(str)
    qtfont_submitter = QtCore.pyqtSignal(str)
    szfont_submitter = QtCore.pyqtSignal(int)
    config_applied = QtCore.pyqtSignal()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def setupUi(self, Form: QtWidgets.QWidget):
        Form.resize(633, 480)
        Form.setWindowTitle("Preferences")
        Form.setMinimumSize(QtCore.QSize(633, 480))
        Form.setMaximumSize(QtCore.QSize(633, 480))

        self.layoutWidget = QtWidgets.QWidget(Form)
        self.layoutWidget.setGeometry(QtCore.QRect(10, 20, 613, 445))
        self.gridLayout = QtWidgets.QGridLayout(self.layoutWidget)
        self.gridLayout.setContentsMargins(6, 6, 6, 6)

        config = configparser.ConfigParser()
        config.read("ui/conf.ini")

        # Labels column
        self.gridLayout.addWidget(QtWidgets.QLabel("Theme :", self.layoutWidget), 0, 0)
        self.gridLayout.addWidget(QtWidgets.QLabel("Font :", self.layoutWidget), 1, 0)
        self.gridLayout.addWidget(QtWidgets.QLabel("Appearance :", self.layoutWidget), 2, 0)
        self.gridLayout.addWidget(QtWidgets.QLabel("Forecasting Method :", self.layoutWidget), 3, 0)
        self.gridLayout.addWidget(QtWidgets.QLabel("Report a Bug :", self.layoutWidget), 4, 0)

        # Theme ComboBox
        self.Themes = QtWidgets.QComboBox(self.layoutWidget)
        self.ThemesList = ["Breeze", "Oxygen", "Fusion", "Windows"]
        self.Themes.addItems(self.ThemesList)
        saved_theme = config["Config1"].get("theme", "Fusion")
        self.Themes.setCurrentIndex(self.ThemesList.index(saved_theme) if saved_theme in self.ThemesList else 2)
        self.Themes.currentTextChanged.connect(self.styles_combo)
        self.gridLayout.addWidget(self.Themes, 0, 1, 1, 2)

        # Font selector + size
        self.fontComboBox = QtWidgets.QFontComboBox(self.layoutWidget)
        self.fontComboBox.setFixedSize(280, 30)
        self.fontComboBox.setCurrentFont(QtGui.QFont(config["Config1"].get("font", "Noto Sans Display")))
        self.fontComboBox.currentFontChanged.connect(self.font_combo)
        self.gridLayout.addWidget(self.fontComboBox, 1, 1, 1, 2)

        self.fontsize = QtWidgets.QSpinBox(self.layoutWidget)
        self.fontsize.setRange(7, 30)
        self.fontsize.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.fontsize.setFixedSize(100, 30)
        self.fontsize.setValue(int(config["Config1"].get("fontsize", "10")))
        self.fontsize.valueChanged.connect(self.size_combo)
        self.gridLayout.addWidget(self.fontsize, 1, 3, 1, 1)

        # Dark Mode RadioButton
        self.dark_radio = QtWidgets.QRadioButton("Dark Mode", self.layoutWidget)
        is_dark = config["Config1"].get("darkmode", "True") == "True"
        self.dark_radio.setChecked(is_dark)
        self.dark_radio.toggled.connect(self.dark)
        self.gridLayout.addWidget(self.dark_radio, 2, 1, 1, 2)

        # Forecasting Method + Timeline ComboBoxes
        self.Methods = QtWidgets.QComboBox(self.layoutWidget)
        self.MethodsList = ["T.S.E", "ARIMA", "SARIMA", "LSTM"]
        self.Methods.addItems(self.MethodsList)
        saved_method = config["Config1"].get("forecasting", "T.S.E")
        if saved_method in ("ML", "DL"):
            saved_method = "LSTM"
        self.Methods.setCurrentIndex(self.MethodsList.index(saved_method) if saved_method in self.MethodsList else 0)
        self.gridLayout.addWidget(self.Methods, 3, 1, 1, 1)

        self.timeline = QtWidgets.QComboBox(self.layoutWidget)
        self.timeList = ["daily", "monthly"]
        self.timeline.addItems(self.timeList)
        saved_tl = config["Config1"].get("timeline", "monthly")
        self.timeline.setCurrentIndex(self.timeList.index(saved_tl) if saved_tl in self.timeList else 1)
        self.gridLayout.addWidget(self.timeline, 3, 2, 1, 1)

        # Report bug box
        self.report_text = QtWidgets.QTextEdit(self.layoutWidget)
        self.report_text.setPlaceholderText("Describe an issue or feature request...")
        self.gridLayout.addWidget(self.report_text, 5, 0, 1, 4)

        self.report = QtWidgets.QPushButton("Report", self.layoutWidget)
        self.report.clicked.connect(self.reportfunction)
        self.gridLayout.addWidget(self.report, 6, 3, 1, 1)

        # Dialog buttons
        self.buttonBox = QtWidgets.QDialogButtonBox(self.layoutWidget)
        self.buttonBox.setStandardButtons(
            QtWidgets.QDialogButtonBox.StandardButton.Close
            | QtWidgets.QDialogButtonBox.StandardButton.Apply
            | QtWidgets.QDialogButtonBox.StandardButton.Reset
        )
        self.buttonBox.button(QtWidgets.QDialogButtonBox.StandardButton.Reset).clicked.connect(self.resetfunction)
        self.buttonBox.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).clicked.connect(self.acceptfunction)
        self.buttonBox.rejected.connect(Form.close)
        self.gridLayout.addWidget(self.buttonBox, 7, 1, 1, 3)

        QtCore.QMetaObject.connectSlotsByName(Form)

    def styles_combo(self):
        self.styles_submitter.emit(self.Themes.currentText())

    def font_combo(self):
        self.qtfont_submitter.emit(self.fontComboBox.currentText())

    def size_combo(self):
        self.szfont_submitter.emit(self.fontsize.value())

    def dark(self):
        self.toggle_submitter.emit("dark" if self.dark_radio.isChecked() else "light")

    def _write_config(self, method: str, theme: str, font: str, fontsize: str, darkmode: str, timeline: str):
        config = configparser.ConfigParser()
        defaults = {
            "forecasting": "T.S.E",
            "theme": "Fusion",
            "font": "Noto Sans Display",
            "fontsize": "10",
            "darkmode": "True",
            "timeline": "monthly",
        }
        config["DEFAULT"] = defaults
        config["Config1"] = {
            "forecasting": method,
            "theme": theme,
            "font": font,
            "fontsize": fontsize,
            "darkmode": darkmode,
            "timeline": timeline,
        }
        with open("ui/conf.ini", "w", encoding="utf-8") as configfile:
            config.write(configfile)

    def resetfunction(self):
        self._write_config("T.S.E", "Fusion", "Noto Sans Display", "10", "True", "monthly")
        self.Themes.setCurrentText("Fusion")
        self.fontComboBox.setCurrentFont(QtGui.QFont("Noto Sans Display"))
        self.fontsize.setValue(10)
        self.Methods.setCurrentText("T.S.E")
        self.timeline.setCurrentText("monthly")
        self.dark_radio.setChecked(True)
        self.config_applied.emit()
        QtWidgets.QMessageBox.information(self.layoutWidget, "Preferences Reset", "Defaults restored and applied.")

    def acceptfunction(self):
        try:
            self._write_config(
                self.Methods.currentText(),
                self.Themes.currentText(),
                self.fontComboBox.currentText(),
                str(self.fontsize.value()),
                str(self.dark_radio.isChecked()),
                self.timeline.currentText(),
            )
            self.config_applied.emit()
            QtWidgets.QMessageBox.information(self.layoutWidget, "Preferences Saved", "Settings saved and applied.")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self.layoutWidget, "Error", f"Could not save preferences:\n{exc}")

    def reportfunction(self):
        textbox_value = self.report_text.toPlainText()
        recipient = "islamtrabeih@azhar.edu.eg,RahmaAshraf64@gmail.com"
        subject = "Star_Light Issue"
        webbrowser.open(f"mailto:?to={recipient}&subject={subject}&body={textbox_value}", new=1)


if __name__ == "__main__":
    import sys

    app = QtWidgets.QApplication(sys.argv)
    Form = QtWidgets.QWidget()
    uiclass = Ui_Form()
    uiclass.setupUi(Form)
    Form.show()
    sys.exit(app.exec())
