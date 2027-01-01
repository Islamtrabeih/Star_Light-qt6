"""Earth Atmosphere forecasting and visualization tab (PyQt6 + PyQtGraph + Embedded PDF Viewer)."""

from __future__ import annotations

import configparser
import os
import numpy as np
from PyQt6 import QtCore, QtWidgets

import atmosphere.composition
import atmosphere.pdf_geni
import atmosphere.plotter
import atmosphere.predict
import atmosphere.recommendation
import methods.implement
import methods.load
import methods.loadcash
from methods.metrics import compute_forecast_uncertainty
from methods.notifier import BackgroundTask, notify_task_finished
from methods.pdf_tools import EmbeddedPdfViewer
from methods.plot import Plot, mount_graph_in_frame


class EarthAtmosphere(QtWidgets.QWidget):
    """Atmosphere tab with settings-controlled method, embedded PyQtGraph & PDF viewer, and async notifications."""

    UNITS = {
        "Density": "(g/cm³)",
        "Temperature": "(K)",
        "Atomic Oxygen": "(atom/cm³)",
        "Oxygen": "(particle/cm³)",
        "Atomic Nitrogen": "(atom/cm³)",
        "Nitrogen": "(particle/cm³)",
        "Helium": "(atom/cm³)",
        "Hydrogen": "(atom/cm³)",
        "Argon": "(atom/cm³)",
    }

    METHOD_INDEX = {"T.S.E": 0, "ARIMA": 1, "SARIMA": 2, "LSTM": 3}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.filepath: str | None = None
        self.new_source = None
        self.manual_sortedx = None
        self.current_graph = None
        self._last_plot_args: dict | None = None
        self._worker: BackgroundTask | None = None
        self.Cashed_results: list = []
        self.Cashed_plots: list = []
        self.Cashed_reports: list = []
        self.ATM_result = [False, [[], []], [[], []], []]
        self._build_ui()

    def _load_config(self) -> configparser.ConfigParser:
        cfg = configparser.ConfigParser()
        cfg.read("ui/conf.ini")
        return cfg

    def _active_method(self) -> str:
        cfg = self._load_config()
        m = cfg["Config1"].get("forecasting", "T.S.E") if "Config1" in cfg else "T.S.E"
        if m in ("ML", "DL"):
            m = "LSTM"
        return m if m in self.METHOD_INDEX else "T.S.E"

    def _build_ui(self):
        self.config = self._load_config()
        self.atmosphere_layout = QtWidgets.QGridLayout(self)
        self.atmosphere_layout.setSpacing(6)

        # --- Data Source GroupBox ---
        self.input_file = QtWidgets.QGroupBox("Data-source", self)
        self.atmo_file_layout = QtWidgets.QGridLayout(self.input_file)

        self.atmo_file_layout.addWidget(QtWidgets.QLabel("Data :", self), 0, 0)
        self.atmo_source = QtWidgets.QComboBox(self)
        self.atmo_source.addItems(["Original", "Manual"])
        self.atmo_file_layout.addWidget(self.atmo_source, 0, 1)

        self.atmo_file_layout.addWidget(QtWidgets.QLabel("Path :", self), 1, 0)
        self.filepass = QtWidgets.QHBoxLayout()
        self.data_pass = QtWidgets.QLineEdit(self)
        self.data_pass.setPlaceholderText("Select CSV file for Manual mode")
        self.pass_butt = QtWidgets.QToolButton(self)
        self.pass_butt.setText(" + ")
        self.filepass.addWidget(self.data_pass)
        self.filepass.addWidget(self.pass_butt)
        self.atmo_file_layout.addLayout(self.filepass, 1, 1)

        self.atmo_file_layout.addWidget(QtWidgets.QLabel("Description :", self), 2, 0)
        self.description_lay = QtWidgets.QHBoxLayout()
        self.atmo_columns = QtWidgets.QSpinBox(self)
        self.atmo_columns.setSpecialValueText("Column")
        self.atmo_columns.setMinimum(2)
        self.atmo_columns.setValue(2)
        self.atmo_columns.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.atmo_seasonality = QtWidgets.QSpinBox(self)
        self.atmo_seasonality.setSpecialValueText("Seasonality")
        self.atmo_seasonality.setRange(2, 1000)
        self.atmo_seasonality.setValue(12)
        self.atmo_seasonality.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.description_lay.addWidget(self.atmo_columns)
        self.description_lay.addWidget(self.atmo_seasonality)
        self.atmo_file_layout.addLayout(self.description_lay, 2, 1)

        self.atmo_file_layout.addWidget(QtWidgets.QLabel("Forecast :", self), 3, 0)
        self.atmo_fsteps = QtWidgets.QSpinBox(self)
        self.atmo_fsteps.setSpecialValueText("Steps")
        self.atmo_fsteps.setRange(1, 500)
        self.atmo_fsteps.setValue(12)
        self.atmo_fsteps.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.atmo_file_layout.addWidget(self.atmo_fsteps, 3, 1)

        self.atmosphere_layout.addWidget(self.input_file, 0, 0, 1, 2)

        # --- Inputs GroupBox ---
        self.input_data = QtWidgets.QGroupBox("Inputs", self)
        self.atmo_date_layout = QtWidgets.QGridLayout(self.input_data)

        self.atmo_date_layout.addWidget(QtWidgets.QLabel("Date :", self), 0, 0)
        self.atmo_day = QtWidgets.QSpinBox(self)
        self.atmo_day.setSpecialValueText("Days")
        self.atmo_day.setRange(1, 31)
        self.atmo_day.setDisabled(True)
        self.atmo_day.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.atmo_day.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.atmo_date_layout.addWidget(self.atmo_day, 0, 1)

        self.atmo_month = QtWidgets.QSpinBox(self)
        self.atmo_month.setSpecialValueText("Months")
        self.atmo_month.setRange(1, 12)
        self.atmo_month.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.atmo_month.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.atmo_date_layout.addWidget(self.atmo_month, 0, 2)

        self.atmo_year = QtWidgets.QSpinBox(self)
        self.atmo_year.setSpecialValueText("Years")
        self.atmo_year.setRange(1996, 2035)
        self.atmo_year.setValue(2026)
        self.atmo_year.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.atmo_year.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.atmo_date_layout.addWidget(self.atmo_year, 0, 3)

        self.atmo_date_layout.addWidget(QtWidgets.QLabel("Height :", self), 1, 0)
        self.height = QtWidgets.QSpinBox(self)
        self.height.setSpecialValueText("Height in Km")
        self.height.setRange(100, 1000)
        self.height.setSingleStep(50)
        self.height.setValue(400)
        self.height.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.height.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.atmo_date_layout.addWidget(self.height, 1, 1)

        prop_row = QtWidgets.QHBoxLayout()
        prop_row.setContentsMargins(0, 0, 0, 0)
        prop_row.setSpacing(6)
        self.atmo_prop_txt = QtWidgets.QLabel("Properties :", self)
        self.atmo_prop_txt.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.atmo_prop_txt.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)
        self.atmo_prop_ls = QtWidgets.QComboBox(self)
        self.atmo_prop_ls.addItems([
            "Density", "Temperature", "Atomic Oxygen", "Oxygen",
            "Atomic Nitrogen", "Nitrogen", "Helium", "Hydrogen", "Argon",
        ])
        self.atmo_prop_ls.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        prop_row.addWidget(self.atmo_prop_txt)
        prop_row.addWidget(self.atmo_prop_ls, stretch=1)
        self.atmo_date_layout.addLayout(prop_row, 1, 2, 1, 2)

        self.atmo_date_layout.addWidget(QtWidgets.QLabel("Location :", self), 2, 0)
        self.latitude = QtWidgets.QLineEdit(self)
        self.latitude.setPlaceholderText("Latitude (deg, default 0)")
        self.latitude.setClearButtonEnabled(True)
        self.latitude.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.latitude.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.longitude = QtWidgets.QLineEdit(self)
        self.longitude.setPlaceholderText("Longitude (deg, default 0)")
        self.longitude.setClearButtonEnabled(True)
        self.longitude.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.longitude.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.lst_spin = QtWidgets.QDoubleSpinBox(self)
        self.lst_spin.setRange(0.0, 23.9)
        self.lst_spin.setDecimals(1)
        self.lst_spin.setValue(12.0)
        self.lst_spin.setPrefix("LST: ")
        self.lst_spin.setSuffix(" h")
        self.lst_spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.lst_spin.setToolTip("Local Solar Time (0–24 h) to capture thermospheric day/night diurnal bulge")
        self.lst_spin.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)

        self.atmo_date_layout.addWidget(self.latitude, 2, 1)
        self.atmo_date_layout.addWidget(self.longitude, 2, 2)
        self.atmo_date_layout.addWidget(self.lst_spin, 2, 3)

        self.atmo_date_layout.setColumnStretch(0, 0)
        self.atmo_date_layout.setColumnStretch(1, 1)
        self.atmo_date_layout.setColumnStretch(2, 1)
        self.atmo_date_layout.setColumnStretch(3, 1)

        self.atmosphere_layout.addWidget(self.input_data, 0, 2, 1, 2)

        # --- Data Table ---
        self.tableWidget = QtWidgets.QTableWidget(self)
        self.tableWidget.setMaximumHeight(105)
        self.tableWidget.setMinimumHeight(80)
        self.atmosphere_layout.addWidget(self.tableWidget, 1, 0, 1, 4)

        # --- Active Method Badge (controlled via Edit -> Preferences) + Result + Hyperparameters ---
        self.method_badge = QtWidgets.QLabel(self)
        self.method_badge.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.method_badge.setToolTip("Change forecasting method in Edit → Preferences")
        self.atmosphere_layout.addWidget(self.method_badge, 2, 0, 1, 1)

        self.atmo_result = QtWidgets.QLineEdit(self)
        self.atmo_result.setReadOnly(True)
        self.atmo_result.setPlaceholderText("Calculated result appears here...")
        self.atmosphere_layout.addWidget(self.atmo_result, 2, 1, 1, 2)

        self.param_stack = QtWidgets.QStackedWidget(self)
        self.param_stack.setMaximumHeight(42)

        # Page 0: T.S.E
        tse_page = QtWidgets.QWidget()
        tse_lay = QtWidgets.QHBoxLayout(tse_page)
        tse_lay.setContentsMargins(0, 0, 0, 0)
        self.atmo_itr = QtWidgets.QSpinBox(self)
        self.atmo_itr.setPrefix("Itr: ")
        self.atmo_itr.setRange(10, 70)
        self.atmo_itr.setValue(20)
        self.atmo_itr.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        tse_lay.addWidget(self.atmo_itr)
        self.param_stack.addWidget(tse_page)

        # Page 1: ARIMA
        arima_page = QtWidgets.QWidget()
        arima_lay = QtWidgets.QHBoxLayout(arima_page)
        arima_lay.setContentsMargins(0, 0, 0, 0)
        self.p = QtWidgets.QSpinBox(self)
        self.p.setRange(1, 100)
        self.p.setValue(5)
        self.p.setPrefix("p:")
        self.d = QtWidgets.QSpinBox(self)
        self.d.setRange(0, 10)
        self.d.setValue(1)
        self.d.setPrefix("d:")
        self.q = QtWidgets.QSpinBox(self)
        self.q.setRange(0, 100)
        self.q.setValue(0)
        self.q.setPrefix("q:")
        for w in (self.p, self.d, self.q):
            w.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            arima_lay.addWidget(w)
        self.param_stack.addWidget(arima_page)

        # Page 2: SARIMA
        sarima_page = QtWidgets.QWidget()
        sarima_lay = QtWidgets.QHBoxLayout(sarima_page)
        sarima_lay.setContentsMargins(0, 0, 0, 0)
        self.Sarima_par = QtWidgets.QLineEdit(self)
        self.Sarima_par.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.Sarima_par.setPlaceholderText("p, d, q, P, D, Q, s")
        self.Sarima_par.setText("2, 1, 0, 1, 1, 0, 12")
        sarima_lay.addWidget(self.Sarima_par)
        self.param_stack.addWidget(sarima_page)

        # Page 3: LSTM
        lstm_page = QtWidgets.QWidget()
        lstm_lay = QtWidgets.QHBoxLayout(lstm_page)
        lstm_lay.setContentsMargins(0, 0, 0, 0)
        self.lstm_win = QtWidgets.QSpinBox(self)
        self.lstm_win.setRange(3, 120)
        self.lstm_win.setValue(12)
        self.lstm_win.setPrefix("W:")
        self.lstm_units = QtWidgets.QSpinBox(self)
        self.lstm_units.setRange(4, 128)
        self.lstm_units.setValue(16)
        self.lstm_units.setPrefix("H:")
        self.lstm_epochs = QtWidgets.QSpinBox(self)
        self.lstm_epochs.setRange(5, 300)
        self.lstm_epochs.setValue(35)
        self.lstm_epochs.setPrefix("Ep:")
        for w in (self.lstm_win, self.lstm_units, self.lstm_epochs):
            w.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            w.setMinimumWidth(118)
            lstm_lay.addWidget(w)
        self.param_stack.addWidget(lstm_page)

        self.atmosphere_layout.addWidget(self.param_stack, 2, 3, 1, 1)

        # --- Action Buttons Column ---
        self.atmo_butt_layout = QtWidgets.QVBoxLayout()
        self.atmo_result_butt = QtWidgets.QPushButton("Result")
        self.atmo_decompose = QtWidgets.QPushButton("Decompose")
        self.atmo_correlation = QtWidgets.QPushButton("Correlation")
        self.atmo_profile = QtWidgets.QPushButton("Alt Profile")
        self.atmo_profile.setToolTip("Plot NRLMSISE-00 vertical profile (100–1000 km) & Day/Night diurnal bulge")
        self.atmo_plot = QtWidgets.QPushButton("Plot")
        self.atmo_save = QtWidgets.QPushButton("Paper")
        self.atmo_save.setEnabled(False)
        for btn in (
            self.atmo_result_butt,
            self.atmo_decompose,
            self.atmo_correlation,
            self.atmo_profile,
            self.atmo_plot,
            self.atmo_save,
        ):
            self.atmo_butt_layout.addWidget(btn)
        self.atmo_butt_layout.addStretch()
        self.atmosphere_layout.addLayout(self.atmo_butt_layout, 3, 0, 1, 1)

        # --- Embedded PyQtGraph / PDF Viewer Frame ---
        self.atmo_visio_frame = QtWidgets.QFrame(self)
        self.atmo_visio_frame.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.atmo_visio_frame_layout = QtWidgets.QVBoxLayout(self.atmo_visio_frame)
        self.atmo_visio_frame_layout.setContentsMargins(2, 2, 2, 2)
        self.atmo_visio_frame.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        placeholder = QtWidgets.QLabel("Click 'Plot' to render an interactive PyQtGraph chart here.")
        placeholder.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.atmo_visio_frame_layout.addWidget(placeholder)
        self.atmosphere_layout.addWidget(self.atmo_visio_frame, 3, 1, 1, 2)

        # --- Recommendations Panel (+1/3 wider, flush right in fullscreen) ---
        self.sat_frame = QtWidgets.QGroupBox("Recommendations", self)
        self.sat_frame.setMinimumWidth(390)
        self.sat_frame.setMaximumWidth(440)
        self.sat_frame.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        self.sat_frame_lay = QtWidgets.QVBoxLayout(self.sat_frame)
        self.satellite = QtWidgets.QComboBox(self)
        self.satellite.addItems([
            "Select Satellite Class",
            "Femto (0.001 m^2, <0.1 kg)",
            "Nano/Pico (0.01:0.04 m^2, ~1:10 kg)",
            "Micro (0.25 m^2, 10~100 kg)",
            "Mini (1 m^2, 100~500 kg)",
            "Small (>500 kg)",
            "Medium (500~1000 kg)",
            "Large (>1000 kg)",
        ])
        self.sat_frame_lay.addWidget(self.satellite)
        self.stext = QtWidgets.QTextEdit(self)
        self.stext.setReadOnly(True)
        self.sat_frame_lay.addWidget(self.stext)
        self.atmosphere_layout.addWidget(self.sat_frame, 3, 3, 1, 1)

        self.atmosphere_layout.setRowStretch(3, 1)
        self.atmosphere_layout.setColumnStretch(0, 0)
        self.atmosphere_layout.setColumnStretch(1, 1)
        self.atmosphere_layout.setColumnStretch(2, 1)
        self.atmosphere_layout.setColumnStretch(3, 0)

        # Connections
        self.atmo_source.currentIndexChanged.connect(self._on_source_change)
        self.pass_butt.clicked.connect(self._select_file)
        self.atmo_result_butt.clicked.connect(lambda: self._run_action("result"))
        self.atmo_plot.clicked.connect(lambda: self._run_action("plot"))
        self.atmo_save.clicked.connect(lambda: self._run_action("paper"))
        self.atmo_decompose.clicked.connect(lambda: self._run_action("decompose"))
        self.atmo_correlation.clicked.connect(lambda: self._run_action("correlation"))
        self.atmo_profile.clicked.connect(lambda: self._run_action("profile"))
        self.satellite.currentIndexChanged.connect(lambda: self._run_action("satellite"))

        self.apply_method_from_config()
        self._on_source_change()

    def apply_method_from_config(self):
        method = self._active_method()
        self.method_badge.setText(f"Method: {method}")
        self.param_stack.setCurrentIndex(self.METHOD_INDEX[method])

    def clear_cache(self):
        self.Cashed_results.clear()
        self.Cashed_plots.clear()
        self.Cashed_reports.clear()

    def _on_source_change(self):
        is_orig = self.atmo_source.currentText() == "Original"
        self.pass_butt.setDisabled(is_orig)
        self.data_pass.setDisabled(is_orig)
        self.atmo_columns.setDisabled(is_orig)
        self.atmo_fsteps.setDisabled(is_orig)
        self.atmo_seasonality.setDisabled(is_orig)
        self.atmo_decompose.setDisabled(is_orig)
        self.atmo_correlation.setDisabled(is_orig)
        self.atmo_month.setDisabled(not is_orig)
        self.atmo_year.setDisabled(not is_orig)
        self.atmo_prop_ls.setDisabled(not is_orig)
        self.height.setDisabled(not is_orig)

    def _select_file(self):
        file_name, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Open CSV Dataset", "", "CSV Files (*.csv);;All Files (*)"
        )
        if file_name:
            self.data_pass.setText(file_name)
            self.filepath = file_name

    def _current_method_params(self):
        method = self._active_method()
        if method == "T.S.E":
            return method, int(self.atmo_itr.value())
        if method == "ARIMA":
            return method, [int(self.p.value()), int(self.d.value()), int(self.q.value())]
        if method == "SARIMA":
            nums = methods.load.Extract(self.Sarima_par.text()).nums()
            if len(nums) < 7:
                raise ValueError("SARIMA requires 7 integers: p, d, q, P, D, Q, s")
            return method, nums[:7]
        return method, [int(self.lstm_win.value()), int(self.lstm_units.value()), int(self.lstm_epochs.value())]

    def _set_busy(self, busy: bool, status_text: str = ""):
        for b in (self.atmo_result_butt, self.atmo_plot, self.atmo_decompose, self.atmo_correlation):
            b.setDisabled(busy)
        if busy:
            if status_text:
                self.atmo_result.setText(status_text)
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        else:
            QtWidgets.QApplication.restoreOverrideCursor()
            self._on_source_change()

    def _populate_table(self, dates, values, label: str):
        self.tableWidget.clear()
        self.tableWidget.setRowCount(2)
        self.tableWidget.setColumnCount(len(values) + 1)
        self.tableWidget.setItem(0, 0, QtWidgets.QTableWidgetItem("Date"))
        self.tableWidget.setItem(1, 0, QtWidgets.QTableWidgetItem(label))
        for i, (dt, val) in enumerate(zip(dates, values), start=1):
            dt_str = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)
            self.tableWidget.setItem(0, i, QtWidgets.QTableWidgetItem(dt_str))
            self.tableWidget.setItem(1, i, QtWidgets.QTableWidgetItem(f"{val:.6g}"))
        self.tableWidget.resizeColumnsToContents()
        self.tableWidget.resizeRowsToContents()

    def _render_cached_graph(self):
        if not self._last_plot_args:
            return
        a = self._last_plot_args
        dark = self._load_config()["Config1"].get("darkmode", "True") == "True"
        widget = Plot.line(
            a["x"], a["y"], out="widget", dark=dark,
            title=a["title"], x_lable="Date", y_lable=a["y_label"], name=a["name"],
        )
        self.current_graph = mount_graph_in_frame(self.atmo_visio_frame, widget)

    def _run_action(self, action: str):
        self.config = self._load_config()
        dark = self.config["Config1"].get("darkmode", "True") == "True"
        height_val = int(self.height.value())
        prop = self.atmo_prop_ls.currentText()
        year_val = int(self.atmo_year.value())
        month_val = int(self.atmo_month.value())
        lat = 0.0 if not self.latitude.text().strip() else float(self.latitude.text())
        lng = 0.0 if not self.longitude.text().strip() else float(self.longitude.text())
        lst_val = float(self.lst_spin.value())
        seasonal_period = int(self.atmo_seasonality.value())
        path = self.data_pass.text().strip()
        column = int(self.atmo_columns.value())
        steps = int(self.atmo_fsteps.value())
        is_orig = self.atmo_source.currentText() == "Original"

        try:
            if action == "profile":
                prof = atmosphere.composition.compute_altitude_profile(
                    year_val, month_val, lat=lat, lng=lng, lst_hour=lst_val
                )
                self.atmo_result.setText(
                    f"Vertical Profile 100–1000 km ({year_val}-{month_val:02d}, LST {lst_val:.1f}h)"
                )
                self.stext.setText(prof["summary"])
                widget = Plot.altitude_profile(
                    prof, out="widget", dark=dark,
                    title=f"NRLMSISE-00 Vertical Profile ({year_val}-{month_val:02d}, LST {lst_val:.1f}h)",
                )
                self.current_graph = mount_graph_in_frame(self.atmo_visio_frame, widget)
                self.atmo_save.setEnabled(True)
                return

            if not is_orig and action in ("result", "decompose", "correlation"):
                if not path or not os.path.exists(path):
                    raise FileNotFoundError("Please select a valid CSV data file.")
                self.new_source = methods.load.Data(path).multi_sort(max(1, column - 1))

            if action in ("result", "plot"):
                method, mkey = self._current_method_params()
                key = [method, height_val, year_val, month_val, prop, lat, lng, lst_val, mkey]

                def _compute():
                    if is_orig:
                        hit, idx = methods.loadcash.CheckCash.check(self.Cashed_results, key)
                        if hit:
                            return {"sort": self.Cashed_results[idx][1], "cached": True}
                        resulter = atmosphere.predict.AtmospherePrediction(
                            height_val, year_val, month_val, prop, lat, lng, lst_hour=lst_val
                        )
                        if method == "T.S.E":
                            sort = resulter.smooth_Prediction(season=144, itr=mkey, report="short")
                        elif method == "ARIMA":
                            sort = resulter.arima_Prediction(*mkey, report="short")
                        elif method == "SARIMA":
                            sort = resulter.sarima_Prediction(*mkey, report="short")
                        else:
                            sort = resulter.lstm_Prediction(*mkey, report="short")
                        return {"sort": sort, "cached": False}
                    else:
                        resulter = methods.implement.Prediction(path, column, steps)
                        if method == "T.S.E":
                            sort = resulter.smooth_Prediction(season=seasonal_period, itr=mkey)
                        elif method == "ARIMA":
                            sort = resulter.arima_Prediction(*mkey)
                        elif method == "SARIMA":
                            sort = resulter.sarima_Prediction(*mkey)
                        else:
                            sort = resulter.lstm_Prediction(*mkey)
                        return {"sort": sort, "cached": False}

                def _on_done(payload, elapsed):
                    self._set_busy(False)
                    sort = payload["sort"]
                    cached = payload["cached"]
                    if is_orig:
                        if not cached:
                            self.Cashed_results.append([key, sort])
                            self.Cashed_reports.append(sort["report"])
                        suffix = " (Cached)" if cached else ""
                        self.atmo_result.setText(f"{sort['observation']:.6g} {self.UNITS[prop]}{suffix}")
                        self.ATM_result = [
                            True,
                            [sort["date"], sort["data"]],
                            [sort["f_date"], sort["f_data"]],
                            key,
                        ]
                        self._populate_table(sort["date"], sort["data"], f"{prop} {self.UNITS[prop]}")
                        if sort.get("f_data"):
                            unc = compute_forecast_uncertainty(sort["data"], sort["f_data"])
                            if self.satellite.currentIndex() == 0:
                                self.stext.setText(unc["summary"])
                        if action == "plot":
                            y_fc = [sort["f_date"], sort["f_data"]] if sort["f_data"] else None
                            self._last_plot_args = {
                                "x": [sort["date"], sort["data"]],
                                "y": y_fc,
                                "title": f"{height_val} km {prop} ({method})",
                                "y_label": f"{prop} {self.UNITS[prop]}",
                                "name": f"{height_val}_{year_val}_{month_val}_{prop}_{method}",
                            }
                            self._render_cached_graph()
                            self.atmo_save.setEnabled(True)
                    else:
                        self.manual_sortedx = sort
                        self.atmo_result.setText(f"{sort['observation']:.6g}")
                        self._populate_table(sort["date"], sort["data"], "Manual Series")
                        if action == "plot":
                            y_fc = [sort["f_date"], sort["f_data"]] if sort["f_data"] else None
                            self._last_plot_args = {
                                "x": [sort["date"], sort["data"]],
                                "y": y_fc,
                                "title": f"Manual Series ({method})",
                                "y_label": "Value",
                                "name": f"manual_{method}",
                            }
                            self._render_cached_graph()
                            self.atmo_save.setEnabled(True)

                    notify_task_finished(
                        self,
                        "Atmosphere Calculation Complete",
                        f"{prop} ({method}) finished successfully.",
                        elapsed,
                        dark=dark,
                    )

                def _on_fail(exc):
                    self._set_busy(False)
                    QtWidgets.QMessageBox.critical(self, "Atmosphere Error", f"{type(exc).__name__}: {exc}")

                self._set_busy(True, f"Computing {prop} with {method}...")
                self._worker = BackgroundTask(_compute, parent=self)
                self._worker.finished_ok.connect(_on_done)
                self._worker.failed.connect(_on_fail)
                self._worker.start()

            elif action == "decompose":
                xdata = np.asarray(self.new_source[f"data{max(1, column - 1)}"], dtype=np.float64)
                widget = Plot.decompose(xdata, seasonal_period=seasonal_period, method="additive", out="widget", dark=dark)
                self.current_graph = mount_graph_in_frame(self.atmo_visio_frame, widget)

            elif action == "correlation":
                xdata = np.asarray(self.new_source[f"data{max(1, column - 1)}"], dtype=np.float64)
                widget = Plot.acf_pacf(
                    xdata, max_lag=seasonal_period * 2, out="widget", dark=dark,
                    title=f"ACF & PACF ({seasonal_period * 2} lags)",
                )
                self.current_graph = mount_graph_in_frame(self.atmo_visio_frame, widget)

            elif action == "paper":
                if self.current_graph is None or not hasattr(self.current_graph, "export_png"):
                    raise RuntimeError("Please click Plot first before opening the PDF report.")
                png_path = self.current_graph.export_png()
                report_txt = (
                    self.Cashed_reports[-1]
                    if self.Cashed_reports
                    else f"{prop} at {height_val} km ({year_val}-{month_val:02d})"
                )
                pdf_path, doc_html = atmosphere.pdf_geni.report_geni(prop, "1965", year_val, report_txt, png_path)
                viewer = EmbeddedPdfViewer(pdf_path, html_source=doc_html, dark=dark)
                viewer.back_requested.connect(self._render_cached_graph)
                self.current_graph = mount_graph_in_frame(self.atmo_visio_frame, viewer)

            elif action == "satellite":
                sat_idx = self.satellite.currentIndex()
                if sat_idx == 0:
                    self.stext.clear()
                    return
                if not self.ATM_result[0]:
                    raise RuntimeError("Click 'Result' or 'Plot' first to compute atmospheric data.")
                metrics = {
                    "Density": atmosphere.recommendation.dnRisk,
                    "Temperature": atmosphere.recommendation.TRisk,
                    "Atomic Oxygen": atmosphere.recommendation.aoRisk,
                    "Oxygen": atmosphere.recommendation.o2Risk,
                    "Atomic Nitrogen": atmosphere.recommendation.anRisk,
                    "Nitrogen": atmosphere.recommendation.n2Risk,
                    "Helium": atmosphere.recommendation.heRisk,
                    "Hydrogen": atmosphere.recommendation.hRisk,
                    "Argon": atmosphere.recommendation.arRisk,
                }
                specs = {
                    1: (0.001, 0.1), 2: (0.04, 10), 3: (0.25, 100), 4: (1.0, 500),
                    5: (1.0, 750), 6: (5.0, 1000), 7: (10.0, 1000),
                }
                forecasts = self.ATM_result[2][1]
                series = forecasts if forecasts else self.ATM_result[1][1]
                mean_val = sum(series) / len(series)
                area_m2, mass_kg = specs[sat_idx]
                self.stext.setText(metrics[prop](mean_val, height_val, area_m2, mass_kg))

        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Atmosphere Error", f"{type(exc).__name__}: {exc}")
