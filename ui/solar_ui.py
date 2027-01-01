"""Solar Activity forecasting and visualization tab (PyQt6 + PyQtGraph + Embedded PDF Viewer)."""

from __future__ import annotations

import configparser
from PyQt6 import QtCore, QtWidgets

import methods.load
import methods.loadcash
import solar.pdf_geni
import solar.predict
from methods.metrics import compute_forecast_uncertainty
from methods.notifier import BackgroundTask, notify_task_finished
from methods.pdf_tools import EmbeddedPdfViewer
from methods.plot import Plot, mount_graph_in_frame


class SolarActivity(QtWidgets.QWidget):
    """Solar Activity tab with settings-controlled method, embedded PyQtGraph & PDF viewer, and async notifications."""

    METHOD_INDEX = {"T.S.E": 0, "ARIMA": 1, "SARIMA": 2, "LSTM": 3}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.solar_results: list = []
        self.solar_plots: list = []
        self.solar_report: list = []
        self.current_table = [False, [[], []], [[], []], []]
        self.current_graph = None
        self._last_plot_args: dict | None = None
        self._worker: BackgroundTask | None = None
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
        self.Solar_main_layout = QtWidgets.QGridLayout(self)
        self.Solar_main_layout.setSpacing(6)

        # --- Inputs GroupBox ---
        self.solar_input = QtWidgets.QGroupBox("Inputs", self)
        self.solar_date_layout = QtWidgets.QGridLayout(self.solar_input)

        self.solar_date_layout.addWidget(QtWidgets.QLabel("Date :", self), 0, 0)
        self.solar_day = QtWidgets.QSpinBox(self)
        self.solar_day.setSpecialValueText("Days")
        self.solar_day.setRange(1, 31)
        self.solar_day.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        if self.config["Config1"].get("timeline", "monthly") == "monthly":
            self.solar_day.setDisabled(True)
        self.solar_date_layout.addWidget(self.solar_day, 0, 1)

        self.solar_month = QtWidgets.QSpinBox(self)
        self.solar_month.setSpecialValueText("Months")
        self.solar_month.setRange(1, 12)
        self.solar_month.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.solar_date_layout.addWidget(self.solar_month, 0, 2)

        self.solar_year = QtWidgets.QSpinBox(self)
        self.solar_year.setSpecialValueText("Years")
        self.solar_year.setRange(1996, 2035)
        self.solar_year.setValue(2026)
        self.solar_year.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.solar_date_layout.addWidget(self.solar_year, 0, 3)

        self.solar_date_layout.addWidget(QtWidgets.QLabel("Properties :", self), 1, 0)
        self.solar_prop_ls = QtWidgets.QComboBox(self)
        self.solar_prop_ls.addItems(["SSN", "F10.7", "CME", "Irradiance"])
        self.solar_date_layout.addWidget(self.solar_prop_ls, 1, 1)

        self.solar_dep_txt = QtWidgets.QLabel("Dependencies :", self)
        self.solar_dep_txt.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.solar_dep_txt.setHidden(True)
        self.solar_date_layout.addWidget(self.solar_dep_txt, 1, 2)

        self.solar_dep_ls = QtWidgets.QComboBox(self)
        self.solar_dep_ls.addItems(["Central PA", "MPA", "Width", "20R Speed", "Linear Speed"])
        self.solar_dep_ls.setHidden(True)
        self.solar_date_layout.addWidget(self.solar_dep_ls, 1, 3)

        self.solar_dep_ls_2 = QtWidgets.QSpinBox(self)
        self.solar_dep_ls_2.setSpecialValueText("Inclination")
        self.solar_dep_ls_2.setRange(0, 360)
        self.solar_dep_ls_2.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.solar_dep_ls_2.setHidden(True)
        self.solar_date_layout.addWidget(self.solar_dep_ls_2, 1, 3)

        self.Solar_main_layout.addWidget(self.solar_input, 0, 0, 1, 4)

        # --- Data Table ---
        self.solartable = QtWidgets.QTableWidget(self)
        self.solartable.setMaximumHeight(105)
        self.solartable.setMinimumHeight(80)
        self.Solar_main_layout.addWidget(self.solartable, 1, 0, 1, 4)

        # --- Active Method Badge (controlled via Edit -> Preferences) + output + params ---
        self.method_badge = QtWidgets.QLabel(self)
        self.method_badge.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.method_badge.setToolTip("Change forecasting method in Edit → Preferences")
        self.Solar_main_layout.addWidget(self.method_badge, 2, 0, 1, 1)

        self.solar_output = QtWidgets.QLineEdit(self)
        self.solar_output.setReadOnly(True)
        self.solar_output.setPlaceholderText("Calculated solar activity value appears here...")
        self.Solar_main_layout.addWidget(self.solar_output, 2, 1, 1, 2)

        self.param_stack = QtWidgets.QStackedWidget(self)
        self.param_stack.setMaximumHeight(42)

        tse_page = QtWidgets.QWidget()
        tse_lay = QtWidgets.QHBoxLayout(tse_page)
        tse_lay.setContentsMargins(0, 0, 0, 0)
        self.solar_itr = QtWidgets.QSpinBox(self)
        self.solar_itr.setPrefix("Itr: ")
        self.solar_itr.setRange(10, 70)
        self.solar_itr.setValue(20)
        self.solar_itr.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        tse_lay.addWidget(self.solar_itr)
        self.param_stack.addWidget(tse_page)

        arima_page = QtWidgets.QWidget()
        arima_lay = QtWidgets.QHBoxLayout(arima_page)
        arima_lay.setContentsMargins(0, 0, 0, 0)
        self.solar_p = QtWidgets.QSpinBox(self)
        self.solar_p.setRange(1, 100)
        self.solar_p.setValue(5)
        self.solar_p.setPrefix("p:")
        self.solar_d = QtWidgets.QSpinBox(self)
        self.solar_d.setRange(0, 10)
        self.solar_d.setValue(1)
        self.solar_d.setPrefix("d:")
        self.solar_q = QtWidgets.QSpinBox(self)
        self.solar_q.setRange(0, 100)
        self.solar_q.setValue(0)
        self.solar_q.setPrefix("q:")
        for w in (self.solar_p, self.solar_d, self.solar_q):
            w.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            arima_lay.addWidget(w)
        self.param_stack.addWidget(arima_page)

        sarima_page = QtWidgets.QWidget()
        sarima_lay = QtWidgets.QHBoxLayout(sarima_page)
        sarima_lay.setContentsMargins(0, 0, 0, 0)
        self.solar_Sarima_par = QtWidgets.QLineEdit(self)
        self.solar_Sarima_par.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.solar_Sarima_par.setPlaceholderText("p, d, q, P, D, Q, s")
        self.solar_Sarima_par.setText("2, 1, 0, 1, 1, 0, 12")
        sarima_lay.addWidget(self.solar_Sarima_par)
        self.param_stack.addWidget(sarima_page)

        lstm_page = QtWidgets.QWidget()
        lstm_lay = QtWidgets.QHBoxLayout(lstm_page)
        lstm_lay.setContentsMargins(0, 0, 0, 0)
        self.solar_lstm_win = QtWidgets.QSpinBox(self)
        self.solar_lstm_win.setRange(3, 120)
        self.solar_lstm_win.setValue(12)
        self.solar_lstm_win.setPrefix("W:")
        self.solar_lstm_units = QtWidgets.QSpinBox(self)
        self.solar_lstm_units.setRange(4, 128)
        self.solar_lstm_units.setValue(16)
        self.solar_lstm_units.setPrefix("H:")
        self.solar_lstm_epochs = QtWidgets.QSpinBox(self)
        self.solar_lstm_epochs.setRange(5, 300)
        self.solar_lstm_epochs.setValue(35)
        self.solar_lstm_epochs.setPrefix("Ep:")
        for w in (self.solar_lstm_win, self.solar_lstm_units, self.solar_lstm_epochs):
            w.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            w.setMinimumWidth(118)
            lstm_lay.addWidget(w)
        self.param_stack.addWidget(lstm_page)

        self.Solar_main_layout.addWidget(self.param_stack, 2, 3, 1, 1)

        # --- Buttons ---
        self.solar_butt_layout = QtWidgets.QVBoxLayout()
        self.solar_result_butt = QtWidgets.QPushButton("Result", self)
        self.solar_plot = QtWidgets.QPushButton("Plot", self)
        self.solar_save = QtWidgets.QPushButton("Paper", self)
        self.solar_save.setEnabled(False)
        for btn in (self.solar_result_butt, self.solar_plot, self.solar_save):
            self.solar_butt_layout.addWidget(btn)
        self.solar_butt_layout.addStretch()
        self.Solar_main_layout.addLayout(self.solar_butt_layout, 3, 0, 1, 1)

        # --- Embedded PyQtGraph / PDF Viewer Area ---
        self.solar_visio_frame = QtWidgets.QFrame(self)
        self.solar_visio_frame.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.solar_visio_frame.setFrameShadow(QtWidgets.QFrame.Shadow.Raised)
        self.solar_webengine_layout = QtWidgets.QVBoxLayout(self.solar_visio_frame)
        self.solar_webengine_layout.setContentsMargins(2, 2, 2, 2)
        self.solar_visio_frame.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        placeholder = QtWidgets.QLabel("Click 'Plot' to render an interactive PyQtGraph solar chart here.")
        placeholder.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.solar_webengine_layout.addWidget(placeholder)
        self.Solar_main_layout.addWidget(self.solar_visio_frame, 3, 1, 1, 2)

        # --- Recommendations Panel (+1/3 wider, flush right in fullscreen) ---
        self.solar_sat_frame = QtWidgets.QGroupBox("Recommendations && Summary", self)
        self.solar_sat_frame.setMinimumWidth(390)
        self.solar_sat_frame.setMaximumWidth(440)
        self.solar_sat_frame.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        self.solarsat_frame_lay = QtWidgets.QVBoxLayout(self.solar_sat_frame)
        self.solarsatellite = QtWidgets.QComboBox(self)
        self.solarsatellite.addItems([
            "Select Satellite Class",
            "Femto (0.001 m^2, <0.1 kg)",
            "Nano/Pico (0.01:0.04 m^2, ~1:10 kg)",
            "Micro (0.25 m^2, 10~100 kg)",
            "Mini (1 m^2, 100~500 kg)",
            "Small (>500 kg)",
            "Medium (500~1000 kg)",
            "Large (>1000 kg)",
        ])
        self.solarsat_frame_lay.addWidget(self.solarsatellite)
        self.stext = QtWidgets.QTextBrowser(self)
        self.solarsat_frame_lay.addWidget(self.stext)
        self.Solar_main_layout.addWidget(self.solar_sat_frame, 3, 3, 1, 1)

        self.Solar_main_layout.setRowStretch(3, 1)
        self.Solar_main_layout.setColumnStretch(0, 0)
        self.Solar_main_layout.setColumnStretch(1, 1)
        self.Solar_main_layout.setColumnStretch(2, 1)
        self.Solar_main_layout.setColumnStretch(3, 0)

        # Signals
        self.solar_prop_ls.currentIndexChanged.connect(self._on_prop_change)
        self.solarsatellite.currentIndexChanged.connect(self._update_satellite_recommendation)
        self.solar_result_butt.clicked.connect(lambda: self._run_action("result"))
        self.solar_plot.clicked.connect(lambda: self._run_action("plot"))
        self.solar_save.clicked.connect(lambda: self._run_action("paper"))
        self.apply_method_from_config()

    def apply_method_from_config(self):
        self.config = self._load_config()
        method = self._active_method()
        self.method_badge.setText(f"Method: {method}")
        self.param_stack.setCurrentIndex(self.METHOD_INDEX[method])
        timeline = self.config["Config1"].get("timeline", "monthly")
        self.solar_day.setDisabled(timeline == "monthly")

    def clear_cache(self):
        self.solar_results.clear()
        self.solar_plots.clear()
        self.solar_report.clear()

    def _update_satellite_recommendation(self):
        sat = self.solarsatellite.currentText()
        base_report = self.solar_report[-1] if self.solar_report else ""
        if sat == "Select Satellite Class":
            self.stext.setText(base_report)
            return

        prop = self.solar_prop_ls.currentText()
        obs_txt = self.solar_output.text().split()[0] if self.solar_output.text().strip() else ""
        try:
            obs_val = float(obs_txt)
        except ValueError:
            obs_val = None

        profiles = {
            "Femto (0.001 m^2, <0.1 kg)": ("Very High drag & SEU sensitivity", "Minimal shielding (<1 mm Al); use latch-up protection and redundant watchdogs."),
            "Nano/Pico (0.01:0.04 m^2, ~1:10 kg)": ("High drag & radiation sensitivity", "Use rad-tolerant COTS MCUs, EDAC memory, and 1.5–2 mm Al chassis shielding."),
            "Micro (0.25 m^2, 10~100 kg)": ("Moderate-High space-weather sensitivity", "Budget 15–20% solar-array EOL margin and automated safe-mode triggers."),
            "Mini (1 m^2, 100~500 kg)": ("Moderate space-weather sensitivity", "Apply 3–4 mm Al equivalent shielding, triple-junction cells, and star-tracker baffling."),
            "Small (>500 kg)": ("Moderate resilience", "Redundant flight computers, active thermal control, and drag make-up propellant margin."),
            "Medium (500~1000 kg)": ("High resilience", "Rad-hardened avionics, deep-dielectric charging mitigation, and CME safe-hold logic."),
            "Large (>1000 kg)": ("Mission-critical resilience", "Full rad-hard architecture, redundant power buses, and operational storm forecasting."),
        }
        sens, design = profiles.get(sat, ("Standard", "Follow standard space-weather design practices."))

        regime = "Nominal Solar Activity"
        if prop == "SSN" and obs_val is not None:
            regime = "Solar Maximum (High Thermospheric Expansion & Drag)" if obs_val > 110 else (
                "Moderate Solar Cycle" if obs_val > 45 else "Solar Minimum (Low Drag, Higher GCR Flux)"
            )
        elif prop == "F10.7" and obs_val is not None:
            regime = "High EUV Heating (F10.7 > 150 sfu)" if obs_val > 150 else (
                "Moderate EUV (100–150 sfu)" if obs_val > 100 else "Quiet Sun (F10.7 ≤ 100 sfu)"
            )
        elif prop == "CME":
            regime = "Coronal Mass Ejection / Geomagnetic Storm Exposure"
        elif prop == "Irradiance":
            regime = "Total Solar Irradiance / Thermal Power Budget Regime"

        rec = (
            f"=== Solar Space-Weather Recommendation ===\n"
            f"Spacecraft Class: {sat}\n"
            f"Active Metric:    {prop}" + (f" ({obs_val:.4g})" if obs_val is not None else "") + "\n"
            f"Regime:           {regime}\n"
            f"Sensitivity:      {sens}\n"
            f"Engineering Guidance:\n"
            f"- {design}\n"
            f"- Monitor F10.7 & geomagnetic storms to anticipate LEO drag spikes and surface charging."
        )
        self.stext.setText((base_report + "\n\n" + rec).strip() if base_report else rec)

    def _on_prop_change(self):
        txt = self.solar_prop_ls.currentText()
        if txt == "CME":
            self.solar_dep_ls_2.setHidden(True)
            self.solar_dep_ls.setVisible(True)
            self.solar_dep_txt.setVisible(True)
        elif txt == "Irradiance":
            self.solar_dep_ls.setHidden(True)
            self.solar_dep_ls_2.setVisible(True)
            self.solar_dep_txt.setVisible(True)
        else:
            self.solar_dep_ls.setHidden(True)
            self.solar_dep_ls_2.setHidden(True)
            self.solar_dep_txt.setHidden(True)

    def _current_method_params(self):
        method = self._active_method()
        if method == "T.S.E":
            return method, int(self.solar_itr.value())
        if method == "ARIMA":
            return method, [int(self.solar_p.value()), int(self.solar_d.value()), int(self.solar_q.value())]
        if method == "SARIMA":
            nums = methods.load.Extract(self.solar_Sarima_par.text()).nums()
            if len(nums) < 7:
                raise ValueError("SARIMA requires 7 integers: p, d, q, P, D, Q, s")
            return method, nums[:7]
        return method, [
            int(self.solar_lstm_win.value()),
            int(self.solar_lstm_units.value()),
            int(self.solar_lstm_epochs.value()),
        ]

    def _set_busy(self, busy: bool, status_text: str = ""):
        self.solar_result_butt.setDisabled(busy)
        self.solar_plot.setDisabled(busy)
        if busy:
            if status_text:
                self.solar_output.setText(status_text)
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        else:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _populate_table(self, dates, values, prop: str):
        self.solartable.clear()
        self.solartable.setRowCount(2)
        if len(values) > 1500:
            dates = dates[-1500:]
            values = values[-1500:]
        self.solartable.setColumnCount(len(values) + 1)
        self.solartable.setItem(0, 0, QtWidgets.QTableWidgetItem("Date"))
        self.solartable.setItem(1, 0, QtWidgets.QTableWidgetItem(prop))
        for i, (dt, val) in enumerate(zip(dates, values), start=1):
            dt_str = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)
            self.solartable.setItem(0, i, QtWidgets.QTableWidgetItem(dt_str))
            self.solartable.setItem(1, i, QtWidgets.QTableWidgetItem(f"{val:.6g}"))
        self.solartable.resizeColumnsToContents()
        self.solartable.resizeRowsToContents()

    def _render_cached_graph(self):
        if not self._last_plot_args:
            return
        a = self._last_plot_args
        dark = self._load_config()["Config1"].get("darkmode", "True") == "True"
        widget = Plot.line(
            a["x"], a["y"], out="widget", dark=dark,
            title=a["title"], x_lable="Date", y_lable=a["y_label"], name=a["name"],
        )
        self.current_graph = mount_graph_in_frame(self.solar_visio_frame, widget)

    def _run_action(self, action: str):
        self.config = self._load_config()
        dark = self.config["Config1"].get("darkmode", "True") == "True"
        timeline = self.config["Config1"].get("timeline", "monthly")
        day_val = int(self.solar_day.value())
        month_val = int(self.solar_month.value())
        year_val = int(self.solar_year.value())
        prop = self.solar_prop_ls.currentText()
        cme_prop = self.solar_dep_ls.currentText()
        incl = int(self.solar_dep_ls_2.value())

        try:
            if action in ("result", "plot"):
                method, mkey = self._current_method_params()
                key = [method, timeline, year_val, month_val, day_val, prop, cme_prop, mkey]

                def _compute():
                    hit, idx = methods.loadcash.CheckCash.check(self.solar_results, key)
                    if hit:
                        return {"sort": self.solar_results[idx][1], "cached": True}
                    resulter = solar.predict.SolarPrediction(year_val, month_val, day_val, timeline=timeline)
                    if method == "T.S.E":
                        sort = resulter.smooth_Prediction(itr=mkey, activity=prop, phi=incl, cme_prop=cme_prop)
                    elif method == "ARIMA":
                        sort = resulter.arima_Prediction(*mkey, activity=prop, phi=incl, cme_prop=cme_prop)
                    elif method == "SARIMA":
                        sort = resulter.sarima_Prediction(*mkey, activity=prop, phi=incl, cme_prop=cme_prop)
                    else:
                        sort = resulter.lstm_Prediction(*mkey, activity=prop, phi=incl, cme_prop=cme_prop)
                    return {"sort": sort, "cached": False}

                def _on_done(payload, elapsed):
                    self._set_busy(False)
                    sort = payload["sort"]
                    cached = payload["cached"]
                    if not cached:
                        self.solar_results.append([key, sort])
                        rep = sort.get("report") or ""
                        if sort.get("f_data"):
                            unc = compute_forecast_uncertainty(sort["data"], sort["f_data"])
                            rep = (rep + "\n\n" + unc["summary"]).strip()
                        self.solar_report.append(rep)
                    suffix = " (Cached)" if cached else ""
                    self.solar_output.setText(f"{sort['observation']:.6g}{suffix}")
                    self._update_satellite_recommendation()
                    self.current_table = [
                        True,
                        [sort["date"], sort["data"]],
                        [sort["f_date"], sort["f_data"]],
                        key,
                    ]
                    self._populate_table(sort["date"], sort["data"], prop)
                    if action == "plot":
                        label = f"CME ({cme_prop})" if prop == "CME" else prop
                        y_fc = [sort["f_date"], sort["f_data"]] if sort["f_data"] else None
                        self._last_plot_args = {
                            "x": [sort["date"], sort["data"]],
                            "y": y_fc,
                            "title": f"{label} ({timeline.capitalize()} • {method})",
                            "y_label": label,
                            "name": f"{timeline}_{year_val}_{month_val}_{prop}_{method}",
                        }
                        self._render_cached_graph()
                        self.solar_save.setEnabled(True)

                    notify_task_finished(
                        self,
                        "Solar Calculation Complete",
                        f"Solar {prop} ({method}) finished successfully.",
                        elapsed,
                        dark=dark,
                    )

                def _on_fail(exc):
                    self._set_busy(False)
                    QtWidgets.QMessageBox.critical(self, "Solar Error", f"{type(exc).__name__}: {exc}")

                self._set_busy(True, f"Computing Solar {prop} with {method}...")
                self._worker = BackgroundTask(_compute, parent=self)
                self._worker.finished_ok.connect(_on_done)
                self._worker.failed.connect(_on_fail)
                self._worker.start()

            elif action == "paper":
                if self.current_graph is None or not hasattr(self.current_graph, "export_png"):
                    raise RuntimeError("Please click Plot first before opening the PDF report.")
                png_path = self.current_graph.export_png()
                report_txt = (
                    self.solar_report[-1]
                    if self.solar_report
                    else f"Solar {prop} report ({year_val}-{month_val:02d})"
                )
                pdf_path, doc_html = solar.pdf_geni.report_geni(prop, "1954", year_val, report_txt, png_path)
                viewer = EmbeddedPdfViewer(pdf_path, html_source=doc_html, dark=dark)
                viewer.back_requested.connect(self._render_cached_graph)
                self.current_graph = mount_graph_in_frame(self.solar_visio_frame, viewer)

        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Solar Error", f"{type(exc).__name__}: {exc}")
