"""Orbital Motion, Debris, Perturbations (Drag / Zonal Harmonics / Drag+Oblateness), Maneuvers & Propagation tab."""

from __future__ import annotations

import configparser
from PyQt6 import QtCore, QtWidgets

import orbit.debris
import orbit.groundtrack
import orbit.lifetime
import orbit.manuver
import orbit.mission_twin
import orbit.orbit
import orbit.perturbation
import orbit.visual
from methods.notifier import BackgroundTask, notify_task_finished
from methods.pdf_tools import EmbeddedPdfViewer, generate_report_pdf
from methods.plot import Plot, mount_graph_in_frame


class OrbitalMotion(QtWidgets.QWidget):
    """Orbit analysis tab with textured 2D/3D globe, Maneuvers, Zonal Harmonics, Drag+Oblateness & PDF viewer."""

    SATELLITE_PROFILES = {
        "Femto (0.001 m^2, <0.1 kg)": {"area": 0.001, "mass": 0.08, "prop": "Passive / drag-sail only", "shield": "Minimal shielding"},
        "Nano/Pico (0.01:0.04 m^2, ~1:10 kg)": {"area": 0.025, "mass": 4.0, "prop": "Cold-gas / MEMS electrospray", "shield": "1.5–2 mm Al COTS"},
        "Micro (0.25 m^2, 10~100 kg)": {"area": 0.25, "mass": 50.0, "prop": "Hall / green monopropellant", "shield": "2–3 mm Al"},
        "Mini (1 m^2, 100~500 kg)": {"area": 1.0, "mass": 250.0, "prop": "Hydrazine / Hall-effect thruster", "shield": "3–4 mm Al"},
        "Small (>500 kg)": {"area": 2.5, "mass": 600.0, "prop": "Monopropellant + electric station-keeping", "shield": "4 mm Al + redundant avionics"},
        "Medium (500~1000 kg)": {"area": 4.5, "mass": 800.0, "prop": "Bipropellant / high-Isp electric", "shield": "Rad-hardened bus"},
        "Large (>1000 kg)": {"area": 12.0, "mass": 2500.0, "prop": "Bipropellant main engine + RCS", "shield": "Full rad-hard & MMOD Whipple shield"},
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_graph = None
        self._last_plot_factory = None
        self._last_orbit_report: str = ""
        self._worker: BackgroundTask | None = None
        self._build_ui()
        Translate.retranslateUi(self)

    def _load_config(self) -> configparser.ConfigParser:
        cfg = configparser.ConfigParser()
        cfg.read("ui/conf.ini")
        return cfg

    def _build_ui(self):
        self.config = self._load_config()
        self.orbit_main_layout = QtWidgets.QGridLayout(self)
        self.orbit_main_layout.setSpacing(6)

        # --- Inputs GroupBox ---
        self.orbit_input = QtWidgets.QGroupBox("Inputs", self)
        self.orbit_inputframe_layout = QtWidgets.QVBoxLayout(self.orbit_input)

        self.orbit_looking_layout = QtWidgets.QGridLayout()
        self.lookingfor = QtWidgets.QLabel("Looking for :", self)
        self.orbit_looking_layout.addWidget(self.lookingfor, 0, 0)

        self.orbit_selection = QtWidgets.QComboBox(self)
        self.orbit_selection.addItems([
            "Debris",
            "Lifetime / Perturbations",
            "Groundtrack",
            "Propagate",
            "Maneuver",
            "Mission Digital Twin",
        ])
        self.orbit_looking_layout.addWidget(self.orbit_selection, 0, 1)

        self.orbit_n = QtWidgets.QSpinBox(self)
        self.orbit_n.setSpecialValueText("Periods")
        self.orbit_n.setRange(1, 20)
        self.orbit_n.setValue(2)
        self.orbit_n.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.orbit_looking_layout.addWidget(self.orbit_n, 0, 2)

        self.orbit_dpi = QtWidgets.QSpinBox(self)
        self.orbit_dpi.setSpecialValueText("dpi")
        self.orbit_dpi.setRange(10, 1000)
        self.orbit_dpi.setValue(90)
        self.orbit_dpi.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.orbit_looking_layout.addWidget(self.orbit_dpi, 0, 3)

        self.orbit_inputframe_layout.addLayout(self.orbit_looking_layout)

        self.orbit_input_layout = QtWidgets.QGridLayout()

        # Primary orbital controls
        self.semi_major = QtWidgets.QDoubleSpinBox(self)
        self.semi_major.setRange(6478.0, 200000.0)
        self.semi_major.setValue(6800.0)
        self.semi_major.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.drag_oblateness = QtWidgets.QComboBox(self)
        self.drag_oblateness.addItems([
            "Drag", "Oblateness", "Drag + Oblateness", "Full Force Model"
        ])

        self.zonal_combo = QtWidgets.QComboBox(self)
        self.zonal_combo.addItems(list(orbit.perturbation.ZONAL_PRESETS.keys()))
        self.zonal_combo.setCurrentText("J2 + J3 + J4")

        self.maneuver_type = QtWidgets.QComboBox(self)
        self.maneuver_type.addItems([
            "Hohmann Transfer",
            "Bi-Elliptic Transfer",
            "Plane Change",
            "Phasing Rendezvous",
            "Lambert Transfer",
            "Low-Thrust Spiral",
        ])

        self.target_radius = QtWidgets.QDoubleSpinBox(self)
        self.target_radius.setRange(6478.0, 300000.0)
        self.target_radius.setValue(42164.0)
        self.target_radius.setPrefix("r2: ")
        self.target_radius.setSuffix(" km")
        self.target_radius.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.mid_radius = QtWidgets.QDoubleSpinBox(self)
        self.mid_radius.setRange(7000.0, 500000.0)
        self.mid_radius.setValue(80000.0)
        self.mid_radius.setPrefix("rb: ")
        self.mid_radius.setSuffix(" km")
        self.mid_radius.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.delta_angle = QtWidgets.QDoubleSpinBox(self)
        self.delta_angle.setRange(-180.0, 180.0)
        self.delta_angle.setDecimals(2)
        self.delta_angle.setValue(28.5)
        self.delta_angle.setPrefix("Δθ/Δi: ")
        self.delta_angle.setSuffix("°")
        self.delta_angle.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.isp_spin = QtWidgets.QDoubleSpinBox(self)
        self.isp_spin.setRange(50.0, 5000.0)
        self.isp_spin.setValue(310.0)
        self.isp_spin.setPrefix("Isp: ")
        self.isp_spin.setSuffix(" s")
        self.isp_spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.tof_spin = QtWidgets.QDoubleSpinBox(self)
        self.tof_spin.setRange(5.0, 10000.0)
        self.tof_spin.setDecimals(1)
        self.tof_spin.setValue(180.0)
        self.tof_spin.setPrefix("TOF: ")
        self.tof_spin.setSuffix(" min")
        self.tof_spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.thrust_spin = QtWidgets.QDoubleSpinBox(self)
        self.thrust_spin.setRange(0.001, 500.0)
        self.thrust_spin.setDecimals(3)
        self.thrust_spin.setValue(0.150)
        self.thrust_spin.setPrefix("T: ")
        self.thrust_spin.setSuffix(" N")
        self.thrust_spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.pert_days = QtWidgets.QDoubleSpinBox(self)
        self.pert_days.setRange(0.2, 365.0)
        self.pert_days.setDecimals(1)
        self.pert_days.setValue(5.0)
        self.pert_days.setPrefix("Days: ")
        self.pert_days.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.inclination = QtWidgets.QDoubleSpinBox(self)
        self.inclination.setDecimals(4)
        self.inclination.setRange(0.0, 360.0)
        self.inclination.setValue(51.6)
        self.inclination.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.d2_3 = QtWidgets.QComboBox(self)
        self.d2_3.addItems(["2D Classic", "3D Classic", "2D RV", "3D RV"])

        self.semi_ecc = QtWidgets.QComboBox(self)
        self.semi_ecc.addItems(["Simplified std", "Simplified SA", "Detailed"])

        self.dateTimeEdit = QtWidgets.QDateTimeEdit(self)
        self.dateTimeEdit.setCalendarPopup(True)
        self.dateTimeEdit.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.dateTimeEdit.setDisplayFormat("dd/MM/yyyy hh:mm:ss AP")
        self.dateTimeEdit.setMinimumDate(QtCore.QDate(1996, 1, 1))
        self.dateTimeEdit.setDateTime(QtCore.QDateTime.currentDateTime())

        self.ecc = QtWidgets.QDoubleSpinBox(self)
        self.ecc.setDecimals(6)
        self.ecc.setRange(0.0, 0.95)
        self.ecc.setSingleStep(0.01)
        self.ecc.setValue(0.001)
        self.ecc.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.right_asc = QtWidgets.QDoubleSpinBox(self)
        self.right_asc.setRange(0.0, 360.0)
        self.right_asc.setValue(45.0)
        self.right_asc.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.arg_perigee = QtWidgets.QDoubleSpinBox(self)
        self.arg_perigee.setRange(0.0, 360.0)
        self.arg_perigee.setValue(120.0)
        self.arg_perigee.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.true_anomaly = QtWidgets.QDoubleSpinBox(self)
        self.true_anomaly.setRange(0.0, 360.0)
        self.true_anomaly.setValue(0.0)
        self.true_anomaly.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.tours = QtWidgets.QDoubleSpinBox(self)
        self.tours.setRange(0.0, 1000.0)
        self.tours.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.area = QtWidgets.QDoubleSpinBox(self)
        self.area.setDecimals(4)
        self.area.setRange(0.0001, 1000.0)
        self.area.setValue(1.0)
        self.area.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.mass = QtWidgets.QDoubleSpinBox(self)
        self.mass.setDecimals(4)
        self.mass.setRange(0.01, 100000.0)
        self.mass.setValue(100.0)
        self.mass.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.sfu = QtWidgets.QDoubleSpinBox(self)
        self.sfu.setDecimals(2)
        self.sfu.setRange(50.0, 400.0)
        self.sfu.setValue(150.0)
        self.sfu.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.gmi = QtWidgets.QDoubleSpinBox(self)
        self.gmi.setDecimals(2)
        self.gmi.setRange(0.0, 400.0)
        self.gmi.setValue(15.0)
        self.gmi.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.orbit_inputframe_layout.addLayout(self.orbit_input_layout)

        # R / V state vector row
        self.orbit_rv_layout = QtWidgets.QGridLayout()
        self.r_vector = QtWidgets.QLabel("R vector (km):", self)
        self.orbit_rv_layout.addWidget(self.r_vector, 0, 0)
        self.orbit_rx = self._make_rv_spin(-1e8, 1e8, -6045.0)
        self.orbit_ry = self._make_rv_spin(-1e8, 1e8, -3490.0)
        self.orbit_rz = self._make_rv_spin(-1e8, 1e8, 2500.0)
        self.orbit_rv_layout.addWidget(self.orbit_rx, 0, 1)
        self.orbit_rv_layout.addWidget(self.orbit_ry, 0, 2)
        self.orbit_rv_layout.addWidget(self.orbit_rz, 0, 3)

        self.v_vector = QtWidgets.QLabel("V vector (km/s):", self)
        self.orbit_rv_layout.addWidget(self.v_vector, 1, 0)
        self.orbit_vx = self._make_rv_spin(-1e5, 1e5, -3.457)
        self.orbit_vy = self._make_rv_spin(-1e5, 1e5, 6.618)
        self.orbit_vz = self._make_rv_spin(-1e5, 1e5, 2.533)
        self.orbit_rv_layout.addWidget(self.orbit_vx, 1, 1)
        self.orbit_rv_layout.addWidget(self.orbit_vy, 1, 2)
        self.orbit_rv_layout.addWidget(self.orbit_vz, 1, 3)
        self.orbit_inputframe_layout.addLayout(self.orbit_rv_layout)

        self.orbit_main_layout.addWidget(self.orbit_input, 0, 0, 1, 3)

        # --- Output summary line + Action buttons ---
        self.orbit_out_data = QtWidgets.QLineEdit(self)
        self.orbit_out_data.setReadOnly(True)
        self.orbit_out_data.setPlaceholderText("Orbital calculation summary appears here...")
        self.orbit_main_layout.addWidget(self.orbit_out_data, 1, 1, 1, 2)

        btn_layout = QtWidgets.QVBoxLayout()
        self.orbit_result_butt = QtWidgets.QPushButton("Result", self)
        self.orbit_plot_butt = QtWidgets.QPushButton("Plot", self)
        self.orbit_save = QtWidgets.QPushButton("Paper", self)
        self.orbit_save.setEnabled(False)
        for btn in (self.orbit_result_butt, self.orbit_plot_butt, self.orbit_save):
            btn_layout.addWidget(btn)
        btn_layout.addStretch()
        self.orbit_main_layout.addLayout(btn_layout, 2, 0, 1, 1)

        # --- Embedded PyQtGraph / 3D Globe / PDF Viewer Area ---
        self.orbit_visio_frame = QtWidgets.QFrame(self)
        self.orbit_visio_frame.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.orbit_visio_frame.setFrameShadow(QtWidgets.QFrame.Shadow.Raised)
        self.orbit_webengine_layout = QtWidgets.QVBoxLayout(self.orbit_visio_frame)
        self.orbit_webengine_layout.setContentsMargins(2, 2, 2, 2)
        self.orbit_visio_frame.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        placeholder = QtWidgets.QLabel("Click 'Plot' to render a 2D map, 3D textured globe, maneuver, or perturbation plot.")
        placeholder.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.orbit_webengine_layout.addWidget(placeholder)
        self.orbit_main_layout.addWidget(self.orbit_visio_frame, 2, 1, 1, 1)

        # --- Recommendations & Orbital Details Panel (+1/3 wider, flush right in fullscreen) ---
        self.orbit_sat_frame = QtWidgets.QGroupBox("Recommendations && Orbital Details", self)
        self.orbit_sat_frame.setMinimumWidth(390)
        self.orbit_sat_frame.setMaximumWidth(440)
        self.orbit_sat_frame.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        self.orbitsat_frame_lay = QtWidgets.QVBoxLayout(self.orbit_sat_frame)
        self.orbitsatellite = QtWidgets.QComboBox(self)
        self.orbitsatellite.addItems([
            "Select Satellite Class",
            "Femto (0.001 m^2, <0.1 kg)",
            "Nano/Pico (0.01:0.04 m^2, ~1:10 kg)",
            "Micro (0.25 m^2, 10~100 kg)",
            "Mini (1 m^2, 100~500 kg)",
            "Small (>500 kg)",
            "Medium (500~1000 kg)",
            "Large (>1000 kg)",
        ])
        self.orbitsat_frame_lay.addWidget(self.orbitsatellite)
        self.orbitstext = QtWidgets.QTextBrowser(self)
        self.orbitsat_frame_lay.addWidget(self.orbitstext)
        self.orbit_main_layout.addWidget(self.orbit_sat_frame, 2, 2, 1, 1)

        self.orbit_main_layout.setRowStretch(2, 1)
        self.orbit_main_layout.setColumnStretch(0, 0)
        self.orbit_main_layout.setColumnStretch(1, 1)
        self.orbit_main_layout.setColumnStretch(2, 0)

        # Signals
        self.drag_oblateness.currentIndexChanged.connect(self._update_input_visibility)
        self.orbit_selection.currentIndexChanged.connect(self._update_input_visibility)
        self.semi_ecc.currentIndexChanged.connect(self._update_input_visibility)
        self.d2_3.currentIndexChanged.connect(self._update_input_visibility)
        self.maneuver_type.currentIndexChanged.connect(self._update_input_visibility)
        self.orbitsatellite.currentIndexChanged.connect(self._on_satellite_class_changed)
        self.orbit_result_butt.clicked.connect(lambda: self._run_action("result"))
        self.orbit_plot_butt.clicked.connect(lambda: self._run_action("plot"))
        self.orbit_save.clicked.connect(lambda: self._run_action("paper"))

        self._update_input_visibility()

    @staticmethod
    def _make_rv_spin(lo, hi, val):
        sp = QtWidgets.QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(4)
        sp.setValue(val)
        sp.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        return sp

    def _clear_grid(self, grid: QtWidgets.QGridLayout):
        while grid.count():
            item = grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setHidden(True)

    def _set_rv_visible(self, visible: bool):
        for i in range(self.orbit_rv_layout.count()):
            w = self.orbit_rv_layout.itemAt(i).widget()
            if w is not None:
                w.setVisible(visible)

    def _update_input_visibility(self):
        mode = self.orbit_selection.currentText()
        pert_mode = self.drag_oblateness.currentText()
        life_sub = self.semi_ecc.currentText()
        d23 = self.d2_3.currentText()
        man_type = self.maneuver_type.currentText()

        self._clear_grid(self.orbit_input_layout)
        self._set_rv_visible(False)

        all_dynamic = (
            self.drag_oblateness, self.semi_ecc, self.zonal_combo, self.maneuver_type,
            self.dateTimeEdit, self.semi_major, self.target_radius, self.mid_radius,
            self.delta_angle, self.isp_spin, self.tof_spin, self.thrust_spin, self.pert_days,
            self.inclination, self.right_asc, self.arg_perigee, self.true_anomaly,
            self.ecc, self.area, self.mass, self.sfu, self.gmi, self.d2_3, self.tours,
            self.orbit_n, self.orbit_dpi,
        )
        for w in all_dynamic:
            w.setHidden(True)

        if mode == "Lifetime / Perturbations":
            self.orbit_looking_layout.addWidget(self.drag_oblateness, 0, 2)
            self.drag_oblateness.setVisible(True)

            if pert_mode == "Drag":
                self.orbit_looking_layout.addWidget(self.semi_ecc, 0, 3)
                self.semi_ecc.setVisible(True)
                if life_sub == "Simplified std":
                    for col, w in enumerate([self.semi_major, self.area, self.mass]):
                        w.setVisible(True)
                        self.orbit_input_layout.addWidget(w, 0, col)
                elif life_sub == "Simplified SA":
                    for col, w in enumerate([self.semi_major, self.area, self.mass, self.sfu, self.gmi]):
                        w.setVisible(True)
                        self.orbit_input_layout.addWidget(w, 0, col)
                else:
                    for col, w in enumerate([self.dateTimeEdit, self.semi_major, self.inclination, self.right_asc, self.arg_perigee]):
                        w.setVisible(True)
                        self.orbit_input_layout.addWidget(w, 0, col)
                    for col, w in enumerate([self.true_anomaly, self.ecc, self.area, self.mass]):
                        w.setVisible(True)
                        self.orbit_input_layout.addWidget(w, 1, col)

            elif pert_mode == "Oblateness":
                self.orbit_looking_layout.addWidget(self.zonal_combo, 0, 3)
                self.zonal_combo.setVisible(True)
                for col, w in enumerate([self.semi_major, self.ecc, self.inclination, self.right_asc, self.arg_perigee]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
                for col, w in enumerate([self.true_anomaly, self.pert_days]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 1, col)

            else:  # Drag + Oblateness OR Full Force Model (J2-J6 + NRLMSISE-00 + SRP + Sun/Moon)
                self.orbit_looking_layout.addWidget(self.zonal_combo, 0, 3)
                self.zonal_combo.setVisible(True)
                for col, w in enumerate([self.semi_major, self.ecc, self.inclination, self.right_asc, self.arg_perigee]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
                for col, w in enumerate([self.area, self.mass, self.sfu, self.gmi, self.pert_days]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 1, col)

        elif mode == "Mission Digital Twin":
            self.orbit_looking_layout.addWidget(self.zonal_combo, 0, 2, 1, 2)
            self.zonal_combo.setVisible(True)
            for col, w in enumerate([self.semi_major, self.ecc, self.inclination, self.sfu, self.gmi]):
                w.setVisible(True)
                self.orbit_input_layout.addWidget(w, 0, col)
            for col, w in enumerate([self.area, self.mass, self.isp_spin, self.pert_days, self.dateTimeEdit]):
                w.setVisible(True)
                self.orbit_input_layout.addWidget(w, 1, col)

        elif mode == "Maneuver":
            self.orbit_looking_layout.addWidget(self.maneuver_type, 0, 2, 1, 2)
            self.maneuver_type.setVisible(True)
            if man_type == "Hohmann Transfer":
                for col, w in enumerate([self.semi_major, self.target_radius, self.mass, self.isp_spin]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
            elif man_type == "Bi-Elliptic Transfer":
                for col, w in enumerate([self.semi_major, self.target_radius, self.mid_radius, self.mass, self.isp_spin]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
            elif man_type == "Plane Change":
                for col, w in enumerate([self.semi_major, self.target_radius, self.delta_angle, self.mass, self.isp_spin]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
            elif man_type == "Lambert Transfer":
                for col, w in enumerate([self.semi_major, self.target_radius, self.delta_angle, self.tof_spin, self.mass]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
                self.isp_spin.setVisible(True)
                self.orbit_input_layout.addWidget(self.isp_spin, 1, 0)
            elif man_type == "Low-Thrust Spiral":
                for col, w in enumerate([self.semi_major, self.target_radius, self.delta_angle, self.thrust_spin, self.mass]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
                self.isp_spin.setVisible(True)
                self.orbit_input_layout.addWidget(self.isp_spin, 1, 0)
            else:  # Phasing Rendezvous
                for col, w in enumerate([self.semi_major, self.delta_angle, self.orbit_n, self.mass, self.isp_spin]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)

        elif mode in ("Groundtrack", "Propagate"):
            self.orbit_looking_layout.addWidget(self.orbit_n, 0, 2)
            self.orbit_looking_layout.addWidget(self.orbit_dpi, 0, 3)
            self.orbit_n.setVisible(True)
            self.orbit_dpi.setVisible(True)
            if "Classic" in d23:
                for col, w in enumerate([self.d2_3, self.dateTimeEdit, self.semi_major, self.inclination, self.right_asc]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 0, col)
                for col, w in enumerate([self.arg_perigee, self.true_anomaly, self.ecc]):
                    w.setVisible(True)
                    self.orbit_input_layout.addWidget(w, 1, col)
            else:
                self.d2_3.setVisible(True)
                self.dateTimeEdit.setVisible(True)
                self.orbit_input_layout.addWidget(self.d2_3, 0, 0)
                self.orbit_input_layout.addWidget(self.dateTimeEdit, 0, 1)
                self._set_rv_visible(True)

        else:  # Debris
            self.orbit_looking_layout.addWidget(self.orbit_n, 0, 2)
            self.orbit_looking_layout.addWidget(self.orbit_dpi, 0, 3)
            self.orbit_n.setVisible(True)
            self.orbit_dpi.setVisible(True)
            for col, w in enumerate([self.d2_3, self.semi_major, self.inclination, self.right_asc, self.arg_perigee]):
                w.setVisible(True)
                self.orbit_input_layout.addWidget(w, 0, col)
            for col, w in enumerate([self.true_anomaly, self.ecc]):
                w.setVisible(True)
                self.orbit_input_layout.addWidget(w, 1, col)

    def _set_busy(self, busy: bool, msg: str = ""):
        self.orbit_result_butt.setDisabled(busy)
        self.orbit_plot_butt.setDisabled(busy)
        if busy:
            if msg:
                self.orbit_out_data.setText(msg)
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        else:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _restore_last_plot(self):
        if self._last_plot_factory is not None:
            widget = self._last_plot_factory()
            self.current_graph = mount_graph_in_frame(self.orbit_visio_frame, widget)

    def _build_satellite_recommendation(self, sat_class: str) -> str:
        prof = self.SATELLITE_PROFILES.get(sat_class)
        if prof is None:
            return ""

        s_a = float(self.semi_major.value())
        ecc = float(self.ecc.value())
        inc = float(self.inclination.value())
        area = float(self.area.value())
        mass = float(self.mass.value())
        max_j = orbit.perturbation.ZONAL_PRESETS.get(self.zonal_combo.currentText(), 4)

        re_km = 6378.137
        hp = max(0.0, s_a * (1.0 - ecc) - re_km)
        ha = max(0.0, s_a * (1.0 + ecc) - re_km)
        mean_alt = max(0.0, s_a - re_km)

        # Orbit regime classification
        if ha < 400.0:
            regime = "VLEO (Very Low Earth Orbit — Severe Drag)"
        elif ha <= 2000.0:
            regime = "LEO (Low Earth Orbit)"
        elif abs(mean_alt - 35786.0) < 400.0 and ecc < 0.05:
            regime = "GEO (Geostationary Orbit)"
        elif ha <= 35786.0:
            regime = "MEO (Medium Earth Orbit)"
        else:
            regime = "HEO / Super-Synchronous Orbit"

        # Ballistic coefficient Bc = m / (Cd * A)
        bc = mass / max(1e-6, 2.2 * area)
        if hp < 350.0:
            drag_advice = "Critical atmospheric drag: active thrust make-up mandatory; rapid deorbit (<months)."
        elif hp < 550.0:
            drag_advice = "High-to-moderate drag: schedule periodic reboost burns; complies naturally with 5-yr deorbit rule."
        elif hp < 850.0:
            drag_advice = "Low drag: multi-year lifetime; include an end-of-life deorbit thruster or drag sail."
        else:
            drag_advice = "Negligible aerodynamic drag: solar radiation pressure & third-body perturbations dominate."

        # Live zonal secular drift rates
        secular = orbit.perturbation.zonal_secular_rates(s_a, ecc, inc, max_j=max_j)
        zonal_notes = []
        if secular["is_sso"]:
            zonal_notes.append("Sun-Synchronous regime (dΩ/dt ≈ +0.986°/day) — ideal for optical/EO payloads.")
        if secular["is_critical_inc"]:
            zonal_notes.append("Critical inclination (frozen apogee, dω/dt ≈ 0) — ideal for Molniya/comms dwell.")
        if not zonal_notes:
            zonal_notes.append(
                f"Nodal precession dΩ/dt = {secular['raan_deg_day']:+.3f}°/day, "
                f"apsidal drift dω/dt = {secular['argp_deg_day']:+.3f}°/day."
            )

        # Debris congestion assessment
        if 400.0 <= hp <= 950.0:
            debris_advice = "High LEO debris density shell (400–950 km): enable conjunction screening & collision-avoidance Δv budget."
        elif abs(mean_alt - 35786.0) < 400.0:
            debris_advice = "GEO protected ring: reserve graveyard-orbit disposal Δv (~11 m/s for +300 km)."
        else:
            debris_advice = "Moderate-to-low cataloged debris flux; standard conjunction monitoring sufficient."

        # Estimated natural lifetime in LEO
        life_line = ""
        if 150.0 <= mean_alt <= 850.0:
            try:
                days = orbit.lifetime.CalassicalLifetime(mass, area, mean_alt).std_density_lifetime(mean_alt)
                life_line = f"Est. Natural Lifetime (Std Atm): ~{days} days ({days / 365.25:.2f} yr)\n"
            except Exception:
                life_line = ""

        return (
            f"=== Satellite Class Orbital Recommendation ===\n"
            f"Class:            {sat_class}\n"
            f"Mass / Area / Bc: {mass:.2f} kg | {area:.4g} m² | Bc = {bc:.1f} kg/m²\n"
            f"Orbit Regime:     {regime}\n"
            f"Perigee / Apogee: {hp:.1f} km / {ha:.1f} km (i = {inc:.2f}°, e = {ecc:.5f})\n"
            f"{life_line}"
            f"Propulsion Class: {prof['prop']}\n"
            f"Protection:       {prof['shield']}\n"
            f"Drag Guidance:    {drag_advice}\n"
            f"Oblateness (J2+): {zonal_notes[0]}\n"
            f"Debris Safety:    {debris_advice}"
        )

    def _set_orbit_report(self, report_text: str):
        """Display the active orbital report alongside any selected satellite-class recommendation."""
        self._last_orbit_report = report_text.strip()
        sat = self.orbitsatellite.currentText()
        rec = self._build_satellite_recommendation(sat)
        if self._last_orbit_report and rec:
            self.orbitstext.setText(f"{self._last_orbit_report}\n\n{rec}")
        else:
            self.orbitstext.setText(self._last_orbit_report or rec)

    def _on_satellite_class_changed(self):
        sat = self.orbitsatellite.currentText()
        prof = self.SATELLITE_PROFILES.get(sat)
        if prof is not None:
            self.area.setValue(prof["area"])
            self.mass.setValue(prof["mass"])
        self._set_orbit_report(self._last_orbit_report)

    def _run_action(self, action: str):
        self.config = self._load_config()
        dark = self.config["Config1"].get("darkmode", "True") == "True"

        s_a = float(self.semi_major.value())
        inc = float(self.inclination.value())
        ria = float(self.right_asc.value())
        arg = float(self.arg_perigee.value())
        tru = float(self.true_anomaly.value())
        ecc = float(self.ecc.value())
        dpi = int(self.orbit_dpi.value())
        per = int(self.orbit_n.value())
        d23 = self.d2_3.currentText()
        mass = float(self.mass.value())
        area = float(self.area.value())
        sfu_val = float(self.sfu.value())
        gmi_val = float(self.gmi.value())
        dt = self.dateTimeEdit.dateTime().toPyDateTime()
        main_mode = self.orbit_selection.currentText()
        pert_mode = self.drag_oblateness.currentText()
        life_sub = self.semi_ecc.currentText()
        max_j = orbit.perturbation.ZONAL_PRESETS.get(self.zonal_combo.currentText(), 4)
        dur_days = float(self.pert_days.value())
        man_type = self.maneuver_type.currentText()
        r2_val = float(self.target_radius.value())
        rb_val = float(self.mid_radius.value())
        d_ang = float(self.delta_angle.value())
        isp_val = float(self.isp_spin.value())

        r_vec = [self.orbit_rx.value(), self.orbit_ry.value(), self.orbit_rz.value()]
        v_vec = [self.orbit_vx.value(), self.orbit_vy.value(), self.orbit_vz.value()]

        try:
            if action == "paper":
                if self.current_graph is None or not hasattr(self.current_graph, "export_png"):
                    raise RuntimeError("Please click Plot first before opening the PDF report.")
                png_path = self.current_graph.export_png()
                info_txt = self.orbitstext.toPlainText() or self.orbit_out_data.text()
                pdf_path, doc_html = generate_report_pdf(
                    output_path="temp/Orbit_Report.pdf",
                    report_title=f"Star-Light Orbit Report ({main_mode})",
                    section_a=f"A. Orbital Analysis Summary ({main_mode})",
                    info_text=info_txt,
                    section_b="B. Orbital Visualization",
                    graph_png_path=png_path,
                )
                viewer = EmbeddedPdfViewer(pdf_path, html_source=doc_html, dark=dark)
                viewer.back_requested.connect(self._restore_last_plot)
                self.current_graph = mount_graph_in_frame(self.orbit_visio_frame, viewer)
                return

            r_a = s_a * (1.0 + ecc)
            r_p = s_a * (1.0 - ecc)

            # --- Coupled Mission Digital Twin Mode ---
            if main_mode == "Mission Digital Twin":
                def _compute_twin():
                    return orbit.mission_twin.run_mission_digital_twin(
                        a_km=s_a, e=ecc, incl_deg=inc, raan_deg=ria, argp_deg=arg, ta_deg=tru,
                        area_m2=area, mass_kg=mass, isp_s=isp_val, duration_days=dur_days,
                        max_j=max_j, f107=sfu_val, ap=gmi_val, epoch_dt=dt,
                    )

                def _on_twin_done(res, elapsed):
                    self._set_busy(False)
                    self.orbit_out_data.setText(res["summary"])
                    self._set_orbit_report(res["report"])
                    if action == "plot":
                        self._last_plot_factory = lambda: Plot.perturbation(
                            res, out="widget", dark=dark, title=res["mode"], name="mission_digital_twin",
                        )
                        self._restore_last_plot()
                        self.orbit_save.setEnabled(True)
                    notify_task_finished(
                        self, "Mission Digital Twin Complete", res["summary"], elapsed, dark=dark
                    )

                def _on_twin_fail(exc):
                    self._set_busy(False)
                    QtWidgets.QMessageBox.critical(self, "Mission Twin Error", f"{type(exc).__name__}: {exc}")

                self._set_busy(True, "Running Coupled Mission Digital Twin (Solar → NRLMSISE-00 → Full-Force RK45)...")
                self._worker = BackgroundTask(_compute_twin, parent=self)
                self._worker.finished_ok.connect(_on_twin_done)
                self._worker.failed.connect(_on_twin_fail)
                self._worker.start()
                return

            # --- Maneuver Mode ---
            if main_mode == "Maneuver":
                if man_type == "Hohmann Transfer":
                    res = orbit.manuver.OrbitalManeuver.hohmann_transfer(s_a, r2_val, mass, isp_val)
                elif man_type == "Bi-Elliptic Transfer":
                    res = orbit.manuver.OrbitalManeuver.bi_elliptic_transfer(s_a, r2_val, rb_val, mass, isp_val)
                elif man_type == "Plane Change":
                    res = orbit.manuver.OrbitalManeuver.plane_change(s_a, r2_val, d_ang, mass, isp_val)
                elif man_type == "Lambert Transfer":
                    res = orbit.manuver.OrbitalManeuver.lambert_transfer(
                        s_a, r2_val, d_ang, float(self.tof_spin.value()), mass, isp_val
                    )
                elif man_type == "Low-Thrust Spiral":
                    res = orbit.manuver.OrbitalManeuver.low_thrust_spiral(
                        s_a, r2_val, d_ang, float(self.thrust_spin.value()), mass, isp_val
                    )
                else:
                    res = orbit.manuver.OrbitalManeuver.phasing_maneuver(s_a, d_ang, per, mass, isp_val)

                self.orbit_out_data.setText(res["summary"])
                self._set_orbit_report(res["report"])
                if action == "plot":
                    self._last_plot_factory = lambda: Plot.maneuver(
                        res, out="widget", dark=dark, title=res["summary"], name="maneuver",
                    )
                    self._restore_last_plot()
                    self.orbit_save.setEnabled(True)
                return

            # --- Lifetime / Perturbations Mode ---
            if main_mode == "Lifetime / Perturbations":
                if pert_mode in ("Oblateness", "Drag + Oblateness", "Full Force Model"):
                    include_drag = pert_mode in ("Drag + Oblateness", "Full Force Model")
                    full_force = pert_mode == "Full Force Model"

                    def _compute_pert():
                        if full_force:
                            return orbit.perturbation.propagate_full_force_model(
                                s_a, ecc, inc, ria, arg, tru,
                                area_m2=area, mass_kg=mass, duration_days=dur_days,
                                max_j=max_j, include_drag=True, use_nrlmsise=True,
                                include_srp=True, include_third_body=True,
                                f107=sfu_val, ap=gmi_val, epoch_dt=dt,
                            )
                        if include_drag:
                            return orbit.perturbation.propagate_drag_and_oblateness(
                                s_a, ecc, inc, ria, arg, tru,
                                area_m2=area, mass_kg=mass, duration_days=dur_days,
                                max_j=max_j, f107=sfu_val, ap=gmi_val, use_nrlmsise=True,
                            )
                        return orbit.perturbation.propagate_oblateness(
                            s_a, ecc, inc, ria, arg, tru, duration_days=dur_days, max_j=max_j,
                        )

                    def _on_pert_done(res, elapsed):
                        self._set_busy(False)
                        self.orbit_out_data.setText(res["summary"])
                        self._set_orbit_report(res["report"])
                        if action == "plot":
                            self._last_plot_factory = lambda: Plot.perturbation(
                                res, out="widget", dark=dark, title=res["mode"], name="perturbation",
                            )
                            self._restore_last_plot()
                            self.orbit_save.setEnabled(True)
                        notify_task_finished(
                            self, "Perturbation Complete", f"{res['mode']} finished.", elapsed, dark=dark
                        )

                    def _on_pert_fail(exc):
                        self._set_busy(False)
                        QtWidgets.QMessageBox.critical(self, "Perturbation Error", f"{type(exc).__name__}: {exc}")

                    self._set_busy(True, f"Propagating {pert_mode} ({self.zonal_combo.currentText()})...")
                    self._worker = BackgroundTask(_compute_pert, parent=self)
                    self._worker.finished_ok.connect(_on_pert_done)
                    self._worker.failed.connect(_on_pert_fail)
                    self._worker.start()
                    return

                # Drag-only modes
                if life_sub == "Detailed":
                    def _compute_drag():
                        atm = orbit.lifetime.Atmosphere()
                        drag = atm.coe_drag(
                            rA=r_a, rP=r_p, i=inc, w=arg, RA=ria, TA=tru,
                            dt=60, area=area, mass=mass, max_steps=15000,
                        )
                        rarp = atm.rarp_drag(drag[2], drag[3], drag[0])
                        return drag, rarp

                    def _on_drag_done(res, elapsed):
                        self._set_busy(False)
                        drag, rarp = res
                        days = drag[4] / 86400.0
                        self.orbit_out_data.setText(f"Detailed RK4 drag propagated: {days:.2f} days")
                        self._set_orbit_report(
                            f"RK4 Integration Steps: {len(drag[0])}\nSimulated Duration: {days:.2f} days"
                        )
                        if action == "plot":
                            self._last_plot_factory = lambda: Plot.drag(
                                drag, rarp, out="widget", dark=dark,
                                title=f"{r_a:.0f}/{r_p:.0f} km Orbit Drag", name="orbit_drag",
                            )
                            self._restore_last_plot()
                            self.orbit_save.setEnabled(True)
                        notify_task_finished(
                            self, "Orbit Drag Complete", f"RK4 drag finished ({days:.2f} days).", elapsed, dark=dark
                        )

                    def _on_drag_fail(exc):
                        self._set_busy(False)
                        QtWidgets.QMessageBox.critical(self, "Orbit Error", f"{type(exc).__name__}: {exc}")

                    self._set_busy(True, "Propagating detailed RK4 atmospheric drag...")
                    self._worker = BackgroundTask(_compute_drag, parent=self)
                    self._worker.finished_ok.connect(_on_drag_done)
                    self._worker.failed.connect(_on_drag_fail)
                    self._worker.start()
                    return

                height = s_a - 6378.0
                calc = orbit.lifetime.CalassicalLifetime(mass, area, height)
                if life_sub == "Simplified SA":
                    days = calc.sfu_lifetime(gmi_val, sfu_val)
                    self.orbit_out_data.setText(f"{days} days to reach 100 km (Solar Activity model)")
                    self._set_orbit_report(
                        f"Initial Altitude: {height:.1f} km\nMass: {mass} kg\nArea: {area} m²\n"
                        f"F10.7: {sfu_val} sfu | Ap: {gmi_val}\nEstimated Lifetime: {days} days ({days / 365.25:.2f} yrs)"
                    )
                    title = f"Lifetime Decay (Solar Activity: {days} days)"
                else:
                    days = calc.std_density_lifetime(height)
                    self.orbit_out_data.setText(f"{days} days to reach 100 km (Standard Atmosphere)")
                    self._set_orbit_report(
                        f"Initial Altitude: {height:.1f} km\nMass: {mass} kg\nArea: {area} m²\n"
                        f"Estimated Lifetime: {days} days ({days / 365.25:.2f} yrs)"
                    )
                    title = f"Lifetime Decay (Standard Atmosphere: {days} days)"
                if action == "plot":
                    self._last_plot_factory = lambda: Plot.lifetime_decay(
                        calc.history_days, calc.history_alt, out="widget", dark=dark, title=title,
                    )
                    self._restore_last_plot()
                    self.orbit_save.setEnabled(True)
                return

            # --- Debris Mode ---
            if main_mode == "Debris":
                summary, details = orbit.debris.Debris.deb_info(r_p, r_a)
                self.orbit_out_data.setText(summary)
                self._set_orbit_report("\n".join(details) if details else summary)
                if action == "plot":
                    mode_23 = "3D" if "3D" in d23 else "2D"
                    self._last_plot_factory = lambda: orbit.debris.Debris.deb_plot(
                        r_p, r_a, ria, tru, arg, inc, per, dpi,
                        out="widget", mode=mode_23, dark=dark, date=dt,
                    )
                    self._restore_last_plot()
                    self.orbit_save.setEnabled(True)

            # --- Groundtrack Mode ---
            elif main_mode == "Groundtrack":
                is_rv = "RV" in d23
                if is_rv:
                    info = orbit.visual.Visual.extract_info(r_vec, v_vec)
                    self.orbit_out_data.setText("RV Orbital Elements Computed")
                    self._set_orbit_report(info)
                else:
                    gt = orbit.groundtrack.GroundTrack().fromClassic(dt, r_p, r_a, ria, tru, arg, inc, per, dpi)
                    self.orbit_out_data.setText(
                        f"Period: {gt['period'] / 60.0:.2f} min  |  Apogee: {r_a - 6378:.1f} km  |  Perigee: {r_p - 6378:.1f} km"
                    )
                    self._set_orbit_report(
                        f"Semi-Major Axis: {s_a:.2f} km\nEccentricity: {ecc:.6f}\n"
                        f"Inclination: {inc:.3f} deg\nRAAN: {ria:.3f} deg\n"
                        f"Arg of Perigee: {arg:.3f} deg\nTrue Anomaly: {tru:.3f} deg\n"
                        f"Orbital Period: {gt['period']:.2f} s ({gt['period'] / 60.0:.2f} min)"
                    )
                if action == "plot":
                    if is_rv:
                        self._last_plot_factory = lambda: orbit.visual.Visual.orbitTrace(
                            date=dt, r=r_vec, v=v_vec, n_periods=per, curve_d=dpi,
                            out="widget", mode=d23, dark=dark,
                        )
                    else:
                        self._last_plot_factory = lambda: orbit.visual.Visual.orbitTrace(
                            date=dt, rP=r_p, rA=r_a, Wo=ria, TAo=tru, wpo=arg, incl=inc,
                            n_periods=per, curve_d=dpi, out="widget", mode=d23, dark=dark,
                        )
                    self._restore_last_plot()
                    self.orbit_save.setEnabled(True)

            # --- Propagate Mode ---
            elif main_mode == "Propagate":
                is_rv = "RV" in d23
                if is_rv:
                    info = orbit.visual.Visual.extract_info(r_vec, v_vec)
                    self.orbit_out_data.setText("Real-Time Propagation Ready (RV)")
                    self._set_orbit_report(info)
                else:
                    gt = orbit.groundtrack.GroundTrack().fromClassic(dt, r_p, r_a, ria, tru, arg, inc, per, dpi)
                    self.orbit_out_data.setText(f"Real-Time Propagation Ready — Period {gt['period'] / 60.0:.2f} min")
                    self._set_orbit_report(
                        f"Points: {len(gt['coordinates'][0])}\nPeriod: {gt['period']:.1f} s\nReal-time step: {gt['delay']:.1f} s/point"
                    )
                if action == "plot":
                    if is_rv:
                        self._last_plot_factory = lambda: orbit.visual.Visual.orbitMonitoring(
                            date=dt, r=r_vec, v=v_vec, n_periods=per, curve_d=max(dpi, 60),
                            out="widget", mode=d23, dark=dark,
                        )
                    else:
                        self._last_plot_factory = lambda: orbit.visual.Visual.orbitMonitoring(
                            date=dt, rP=r_p, rA=r_a, Wo=ria, TAo=tru, wpo=arg, incl=inc,
                            n_periods=per, curve_d=max(dpi, 60), out="widget", mode=d23, dark=dark,
                        )
                    self._restore_last_plot()
                    self.orbit_save.setEnabled(True)

        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Orbit Error", f"{type(exc).__name__}: {exc}")


class Translate:
    @staticmethod
    def retranslateUi(widget: OrbitalMotion):
        _t = QtCore.QCoreApplication.translate
        widget.semi_major.setSpecialValueText(_t("MainWindow", "Semi-Major Axis km"))
        widget.inclination.setSpecialValueText(_t("MainWindow", "Inclination in Deg"))
        widget.ecc.setSpecialValueText(_t("MainWindow", "Eccentricity"))
        widget.sfu.setSpecialValueText(_t("MainWindow", "Solar Flux unit"))
        widget.gmi.setSpecialValueText(_t("MainWindow", "Geomagnetic Index"))
        widget.right_asc.setSpecialValueText(_t("MainWindow", "Right-Ascension"))
        widget.arg_perigee.setSpecialValueText(_t("MainWindow", "Argument of Perigee"))
        widget.true_anomaly.setSpecialValueText(_t("MainWindow", "True-Anomaly"))
        widget.tours.setSpecialValueText(_t("MainWindow", "Tours"))
        widget.mass.setSpecialValueText(_t("MainWindow", "Mass in Kg"))
        widget.area.setSpecialValueText(_t("MainWindow", "Area in m^2"))
        widget.semi_major.setToolTip("Initial semi-major axis / radius r1 (km); Earth radius is 6378 km.")
        widget.target_radius.setToolTip("Target orbit radius r2 (km) for transfer or plane change.")
        widget.mid_radius.setToolTip("Intermediate apoapsis radius rb (km) for Bi-Elliptic transfer.")
        widget.delta_angle.setToolTip("Inclination change Δi (Plane Change) or phase angle Δθ (Phasing) in degrees.")
        widget.isp_spin.setToolTip("Engine specific impulse Isp (seconds) for Tsiolkovsky propellant estimate.")
        widget.pert_days.setToolTip("Propagation duration in days for Zonal Harmonics / Drag + Oblateness.")
        widget.zonal_combo.setToolTip("Earth oblateness zonal harmonic order (J2, J2+J3, J2+J3+J4, Full J2–J6).")
        widget.mass.setToolTip("Total spacecraft mass (kg).")
        widget.area.setToolTip("Cross-sectional drag area facing the atmosphere (m²).")
        widget.inclination.setToolTip("Orbital inclination (degrees).")
        widget.ecc.setToolTip("Orbital eccentricity (0 = circular, < 1 = elliptical).")
        widget.right_asc.setToolTip("Right ascension of ascending node Ω (degrees).")
        widget.arg_perigee.setToolTip("Argument of perigee ω (degrees).")
        widget.true_anomaly.setToolTip("Initial true anomaly ν (degrees).")
