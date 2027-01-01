"""Real-time TLE Live Satellite Graph View & Textured 2D/3D Orbit Player (PyQt6 + PyQtGraph)."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timezone
from math import acos, cos, pi, radians, sin
import numpy as np

from PyQt6 import QtCore, QtWidgets
import pyqtgraph as pg

from methods.constants import Re
from methods.globe import EarthGlobe3DWidget
from methods.plot import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    GraphContainer,
    Plot,
    _style_plot_item,
    resolve_color,
    split_antimeridian,
)
from orbit.tle import (
    TLE_PRESETS,
    fetch_celestrak_tle,
    latlon_alt_to_ecef,
    observer_look_angles,
    parse_tle,
    predict_ground_passes,
    propagate_tle_ecef,
)
from methods.notifier import BackgroundTask, notify_task_finished


def _footprint_circle(lat_deg: float, lon_deg: float, alt_km: float, n_pts: int = 72):
    """Compute approximate satellite ground visibility circle (lon, lat) in degrees."""
    alt_km = max(50.0, float(alt_km))
    rho = acos(min(1.0, Re / (Re + alt_km)))
    lat1 = radians(lat_deg)
    lon1 = radians(lon_deg)
    az = np.linspace(0.0, 2.0 * pi, n_pts)
    sin_lat2 = sin(lat1) * cos(rho) + cos(lat1) * sin(rho) * np.cos(az)
    lat2 = np.arcsin(np.clip(sin_lat2, -1.0, 1.0))
    lon2 = lon1 + np.arctan2(
        np.sin(az) * sin(rho) * cos(lat1),
        cos(rho) - sin(lat1) * sin_lat2,
    )
    lon_d = ((np.degrees(lon2) + 180.0) % 360.0) - 180.0
    lat_d = np.degrees(lat2)
    return split_antimeridian(lon_d, lat_d)


def _solar_terminator(utc_dt: datetime, n_pts: int = 180):
    doy = utc_dt.timetuple().tm_yday
    decl_rad = radians(23.44 * sin(2.0 * pi * (doy - 81) / 365.25))
    utc_hours = utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
    subsolar_lon = ((12.0 - utc_hours) * 15.0 + 180.0) % 360.0 - 180.0
    lons = np.linspace(-180.0, 180.0, n_pts)
    if abs(decl_rad) < 1e-4:
        decl_rad = 1e-4
    ha = np.radians(lons - subsolar_lon)
    lats = np.degrees(np.arctan(-np.cos(ha) / np.tan(decl_rad)))
    return lons, lats


class LiveTrackPlayer(GraphContainer):
    """Animated real-speed groundtrack & 3D textured globe player for Orbit -> Propagate."""

    def __init__(
        self,
        lon,
        lat,
        altitude=None,
        delay_sec: float = 5.0,
        title: str = "Live Satellite Propagation",
        mode: str = "2D",
        dark: bool = True,
        color: str = "orange",
        b_color: str = "#0E1218",
        parent: QtWidgets.QWidget | None = None,
    ):
        super().__init__(title=title, dark=dark, default_name="live_propagation", parent=parent)
        self._lon = ((np.asarray(lon, dtype=np.float64) + 180.0) % 360.0) - 180.0
        self._lat = np.asarray(lat, dtype=np.float64)
        self._alt = (
            np.asarray(altitude, dtype=np.float64)
            if altitude is not None
            else np.full_like(self._lon, 450.0)
        )
        self._ecef = latlon_alt_to_ecef(self._lon, self._lat, self._alt)
        self._delay_sec = max(0.05, float(delay_sec))
        self._is_3d = isinstance(mode, str) and "3D" in mode.upper()
        self._color = resolve_color(color)
        self._b_color = b_color
        self._pos_f = 0.0
        self._playing = True
        self._last_wall = time.monotonic()

        self.play_btn = self.make_smart_button("⏸", "Pause / Play animation")
        self.play_btn.clicked.connect(self._toggle_play)
        self.extra_controls_layout.addWidget(self.play_btn)

        self.speed_combo = QtWidgets.QComboBox()
        self.speed_combo.addItems(["1x (Real)", "10x", "60x", "300x"])
        self.speed_combo.setCurrentText("1x (Real)")
        self.speed_combo.setFixedHeight(22)
        self.extra_controls_layout.addWidget(self.speed_combo)

        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        if self._is_3d:
            self._globe = EarthGlobe3DWidget(dark=dark, resolution=320)
            if self._lon.size > 0:
                self._globe.set_camera(float(self._lon[0]), float(self._lat[0]) * 0.5)
            self.set_content(self._globe, self._globe.plot_item)
        else:
            self._pw = pg.PlotWidget()
            self._pw.setBackground(b_color if dark else palette["background"])
            self._plot = self._pw.getPlotItem()
            _style_plot_item(self._plot, "", "Longitude (deg)", "Latitude (deg)", dark, b_color)
            Plot.draw_2d_earth_map(self._plot, dark)
            s_lon, s_lat = split_antimeridian(self._lon, self._lat)
            self._plot.plot(
                s_lon, s_lat,
                pen=pg.mkPen(self._color, width=1.6, style=QtCore.Qt.PenStyle.DashLine),
                connect="finite",
            )
            self._trail = self._plot.plot([], [], pen=pg.mkPen(self._color, width=2.8), connect="finite")
            self._marker = self._plot.plot(
                [], [], pen=None, symbol="o", symbolSize=13,
                symbolBrush="#A2E4B8", symbolPen=pg.mkPen("#FFFFFF", width=1.6),
            )
            self.set_content(self._pw, self._plot)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(100)
        self._render_frame()

    def _toggle_play(self):
        self._playing = not self._playing
        self._last_wall = time.monotonic()
        self.play_btn.setText("⏸" if self._playing else "▶")

    def _warp(self) -> float:
        txt = self.speed_combo.currentText().split()[0].replace("x", "")
        try:
            return float(txt)
        except ValueError:
            return 1.0

    def stop_animation(self):
        self._playing = False
        if self._timer.isActive():
            self._timer.stop()

    def closeEvent(self, event):
        self.stop_animation()
        super().closeEvent(event)

    def _step(self):
        if not self._playing or self._lon.size == 0:
            return
        now = time.monotonic()
        dt = now - self._last_wall
        self._last_wall = now
        # Advance smoothly at real physical orbital speed (scaled by selected speed multiplier)
        self._pos_f = (self._pos_f + (dt * self._warp()) / self._delay_sec) % self._lon.size
        self._render_frame()

    def _render_frame(self):
        if self._lon.size == 0:
            return
        idx = int(self._pos_f) % self._lon.size
        cur_lon = float(self._lon[idx])
        cur_lat = float(self._lat[idx])
        cur_alt = float(self._alt[idx])
        self.coord_label.setText(
            f"  Lon: {cur_lon:+.2f}°  Lat: {cur_lat:+.2f}°  Alt: {cur_alt:.1f} km  [{idx + 1}/{self._lon.size}]"
        )

        if self._is_3d:
            self._globe.set_tracks(
                [{
                    "ecef": self._ecef,
                    "color": self._color,
                    "width": 2.4,
                    "marker_idx": idx,
                    "marker_color": "#A2E4B8",
                    "marker_size": 13,
                }],
                auto_view=False,
            )
        else:
            tlon, tlat = split_antimeridian(self._lon[: idx + 1], self._lat[: idx + 1])
            self._trail.setData(tlon, tlat)
            self._marker.setData([cur_lon], [cur_lat])


class LiveSatelliteView(QtWidgets.QWidget):
    """Real-Time TLE Satellite Tracker with Textured 2D Earth Map, 3D Textured Sphere & Live Telemetry."""

    def __init__(self, dark: bool = True, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.dark = dark
        self._playing = True
        self._view_mode = "2D"
        self._sim_offset_sec = 0.0
        self._last_wall = time.monotonic()
        self._tle: dict | None = None
        self._fetch_worker: BackgroundTask | None = None
        self._cached_passes: list[dict] = []

        self._max_history = 300
        self._hist_t: deque[float] = deque(maxlen=self._max_history)
        self._hist_alt: deque[float] = deque(maxlen=self._max_history)
        self._hist_vel: deque[float] = deque(maxlen=self._max_history)
        self._start_ts = time.time()

        self._build_ui()
        self._load_preset(self.preset_combo.currentText())

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(250)  # 4 Hz live UTC tracking

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # --- Top Control & TLE Input GroupBox ---
        ctrl_group = QtWidgets.QGroupBox("Live Satellite TLE Tracker (Real-Time Orbital Speed)")
        ctrl_layout = QtWidgets.QGridLayout(ctrl_group)
        ctrl_layout.setContentsMargins(8, 12, 8, 8)
        ctrl_layout.setSpacing(6)

        ctrl_layout.addWidget(QtWidgets.QLabel("Satellite:"), 0, 0)
        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.addItems(list(TLE_PRESETS.keys()) + ["Custom TLE"])
        self.preset_combo.currentTextChanged.connect(self._on_preset_changed)
        ctrl_layout.addWidget(self.preset_combo, 0, 1)

        ctrl_layout.addWidget(QtWidgets.QLabel("View:"), 0, 2)
        self.mode_combo = QtWidgets.QComboBox()
        self.mode_combo.addItems(["2D Earth Map", "3D Textured Globe", "Pass Skyplot"])
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        ctrl_layout.addWidget(self.mode_combo, 0, 3)

        ctrl_layout.addWidget(QtWidgets.QLabel("Speed:"), 0, 4)
        self.warp_combo = QtWidgets.QComboBox()
        self.warp_combo.addItems(["1x (Real-Time)", "10x", "60x", "300x"])
        self.warp_combo.setCurrentText("1x (Real-Time)")
        self.warp_combo.setToolTip("1x tracks the satellite at its exact real-time orbital speed")
        ctrl_layout.addWidget(self.warp_combo, 0, 5)

        self.follow_check = QtWidgets.QCheckBox("Lock Globe")
        self.follow_check.setChecked(True)
        self.follow_check.setToolTip("Automatically keep the 3D globe centered on the satellite")
        ctrl_layout.addWidget(self.follow_check, 0, 6)

        self.play_btn = QtWidgets.QPushButton("Pause")
        self.play_btn.clicked.connect(self._toggle_play)
        ctrl_layout.addWidget(self.play_btn, 0, 7)

        self.now_btn = QtWidgets.QPushButton("Sync UTC Now")
        self.now_btn.clicked.connect(self._sync_now)
        ctrl_layout.addWidget(self.now_btn, 0, 8)

        # Row 1 & 2: NORAD Two-Line Elements (TLE) inputs + CelesTrak Live Fetch + Observer Station
        ctrl_layout.addWidget(QtWidgets.QLabel("TLE Line 1:"), 1, 0)
        self.tle_line1 = QtWidgets.QLineEdit()
        self.tle_line1.setPlaceholderText("1 25544U 98067A   ...")
        ctrl_layout.addWidget(self.tle_line1, 1, 1, 1, 6)

        self.apply_tle_btn = QtWidgets.QPushButton("Track TLE")
        self.apply_tle_btn.clicked.connect(self._apply_tle_inputs)
        ctrl_layout.addWidget(self.apply_tle_btn, 1, 7)

        self.fetch_tle_btn = QtWidgets.QPushButton("Fetch CelesTrak")
        self.fetch_tle_btn.setToolTip("Fetch latest NORAD TLE from CelesTrak by Catalog ID")
        self.fetch_tle_btn.clicked.connect(self._fetch_live_tle)
        ctrl_layout.addWidget(self.fetch_tle_btn, 1, 8)

        ctrl_layout.addWidget(QtWidgets.QLabel("TLE Line 2:"), 2, 0)
        self.tle_line2 = QtWidgets.QLineEdit()
        self.tle_line2.setPlaceholderText("2 25544  51.6356 ...")
        ctrl_layout.addWidget(self.tle_line2, 2, 1, 1, 4)

        obs_lay = QtWidgets.QHBoxLayout()
        obs_lay.setSpacing(4)
        self.obs_lat = QtWidgets.QDoubleSpinBox()
        self.obs_lat.setRange(-90.0, 90.0)
        self.obs_lat.setValue(30.04)
        self.obs_lat.setDecimals(2)
        self.obs_lat.setPrefix("Obs Lat: ")
        self.obs_lat.setSuffix("°")
        self.obs_lat.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.obs_lat.valueChanged.connect(self._refresh_passes)

        self.obs_lon = QtWidgets.QDoubleSpinBox()
        self.obs_lon.setRange(-180.0, 180.0)
        self.obs_lon.setValue(31.24)
        self.obs_lon.setDecimals(2)
        self.obs_lon.setPrefix("Lon: ")
        self.obs_lon.setSuffix("°")
        self.obs_lon.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.obs_lon.valueChanged.connect(self._refresh_passes)

        obs_lay.addWidget(self.obs_lat)
        obs_lay.addWidget(self.obs_lon)
        ctrl_layout.addLayout(obs_lay, 2, 5, 1, 2)

        self.export_btn = QtWidgets.QPushButton("Save Live PNG")
        self.export_btn.clicked.connect(self._export_snapshot)
        ctrl_layout.addWidget(self.export_btn, 2, 7, 1, 2)

        root.addWidget(ctrl_group)

        # --- Telemetry Readout Bar ---
        self.telemetry_label = QtWidgets.QLabel("Initializing real-time TLE telemetry...")
        self.telemetry_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.telemetry_label)

        # --- Main Splitter: Left = 2D Earth Map / 3D Textured Sphere, Right = Live Telemetry Plots ---
        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)

        self.view_stack = QtWidgets.QStackedWidget()
        # Page 0: 2D Textured Earth Map
        self.map_pw = pg.PlotWidget()
        self.map_plot = self.map_pw.getPlotItem()
        self.view_stack.addWidget(self.map_pw)

        # Page 1: 3D Textured Earth Sphere
        self.globe_3d = EarthGlobe3DWidget(dark=self.dark, resolution=340)
        self.view_stack.addWidget(self.globe_3d)

        # Page 2: Ground-Station Azimuth-Elevation Polar Pass Skyplot + Pass Table
        sky_page = QtWidgets.QWidget()
        sky_lay = QtWidgets.QVBoxLayout(sky_page)
        sky_lay.setContentsMargins(0, 0, 0, 0)
        sky_lay.setSpacing(4)
        self.sky_pw = pg.PlotWidget()
        self.sky_plot = self.sky_pw.getPlotItem()
        sky_lay.addWidget(self.sky_pw, stretch=3)
        self.pass_browser = QtWidgets.QTextBrowser()
        self.pass_browser.setMaximumHeight(150)
        sky_lay.addWidget(self.pass_browser, stretch=1)
        self.view_stack.addWidget(sky_page)

        splitter.addWidget(self.view_stack)

        # Right: Live Telemetry Graphs
        self.telem_glw = pg.GraphicsLayoutWidget()
        self.alt_plot = self.telem_glw.addPlot(row=0, col=0)
        self.vel_plot = self.telem_glw.addPlot(row=1, col=0)
        self.vel_plot.setXLink(self.alt_plot)
        splitter.addWidget(self.telem_glw)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, stretch=1)

        self._apply_theme_styles()
        self._setup_plot_items()

    def _apply_theme_styles(self):
        self.telemetry_label.setStyleSheet(
            "padding: 6px; border-radius: 6px; font-weight: 600; "
            "background-color: #141A23; color: #40E0D0; border: 1px solid #232525;"
            if self.dark
            else "padding: 6px; border-radius: 6px; font-weight: 600; "
            "background-color: #F1F5F9; color: #0F766E; border: 1px solid #CBD5E1;"
        )

    def _setup_plot_items(self):
        palette = DARK_PALETTE if self.dark else LIGHT_PALETTE
        self.map_pw.setBackground(palette["background"])
        self.telem_glw.setBackground(palette["background"])
        self.globe_3d.set_theme(self.dark)

        self.map_plot.clear()
        _style_plot_item(self.map_plot, "Live Real-Time TLE Groundtrack", "Longitude (deg)", "Latitude (deg)", self.dark)
        Plot.draw_2d_earth_map(self.map_plot, self.dark)

        self._term_curve = self.map_plot.plot(
            [], [], pen=pg.mkPen("#F59E0B", width=1.2, style=QtCore.Qt.PenStyle.DashLine)
        )
        self._past_curve = self.map_plot.plot(
            [], [], pen=pg.mkPen((255, 165, 0, 140), width=2.0), connect="finite"
        )
        self._future_curve = self.map_plot.plot(
            [], [], pen=pg.mkPen("#FF5252", width=2.4), connect="finite"
        )
        self._footprint_curve = self.map_plot.plot(
            [], [], pen=pg.mkPen("#40E0D0", width=1.6), connect="finite"
        )
        self._sat_marker = self.map_plot.plot(
            [], [], pen=None, symbol="o", symbolSize=13,
            symbolBrush="#FFFFFF", symbolPen=pg.mkPen("#FF5252", width=2.2),
        )
        self._sat_marker.setZValue(50)

        self.alt_plot.clear()
        _style_plot_item(self.alt_plot, "Live Altitude (km)", "Elapsed (min)", "Altitude (km)", self.dark)
        self._alt_curve = self.alt_plot.plot([], [], pen=pg.mkPen("#FFA500", width=2.2))

        self.vel_plot.clear()
        _style_plot_item(self.vel_plot, "Live Orbital Speed (km/s)", "Elapsed (min)", "Speed (km/s)", self.dark)
        self._vel_curve = self.vel_plot.plot([], [], pen=pg.mkPen("#40E0D0", width=2.2))

        self._setup_skyplot()

    def _setup_skyplot(self):
        palette = DARK_PALETTE if self.dark else LIGHT_PALETTE
        self.sky_pw.setBackground(palette["background"])
        self.sky_plot.clear()
        self.sky_plot.setAspectLocked(True, 1.0)
        self.sky_plot.hideAxis("left")
        self.sky_plot.hideAxis("bottom")
        self.sky_plot.setTitle("Ground-Station Pass Polar Skyplot (Az/El)", color=palette["title"], size="11pt")

        ring_pen = pg.mkPen(palette["graticule"], width=1.1)
        ang = np.linspace(0.0, 2.0 * pi, 128)
        for el_ring in (0.0, 30.0, 60.0):
            rad = 90.0 - el_ring
            self.sky_plot.plot(rad * np.sin(ang), rad * np.cos(ang), pen=ring_pen)
            lbl = pg.TextItem(f"{int(el_ring)}°", color=palette["axis"])
            lbl.setPos(3.0, rad - 3.0)
            self.sky_plot.addItem(lbl)
        self.sky_plot.plot([0, 0], [-92, 92], pen=ring_pen)
        self.sky_plot.plot([-92, 92], [0, 0], pen=ring_pen)
        for txt, px, py in [("N (0°)", -10, 102), ("E (90°)", 94, 4), ("S (180°)", -12, -96), ("W (270°)", -112, 4)]:
            ti = pg.TextItem(txt, color=palette["title"])
            ti.setPos(px, py)
            self.sky_plot.addItem(ti)

        self._sky_pass_curve = self.sky_plot.plot([], [], pen=pg.mkPen("#40E0D0", width=2.8))
        self._sky_live_marker = self.sky_plot.plot(
            [], [], pen=None, symbol="o", symbolSize=12,
            symbolBrush="#FFA500", symbolPen=pg.mkPen("#FFFFFF", width=2.0),
        )
        self.sky_plot.setRange(xRange=(-118, 118), yRange=(-108, 108), padding=0.02)

    def _refresh_passes(self):
        if self._tle is None:
            return
        now_ts = time.time() + self._sim_offset_sec
        self._cached_passes = predict_ground_passes(
            self._tle,
            obs_lat_deg=float(self.obs_lat.value()),
            obs_lon_deg=float(self.obs_lon.value()),
            start_ts=now_ts,
            hours=24.0,
            min_el_deg=10.0,
        )
        if not self._cached_passes:
            self._sky_pass_curve.setData([], [])
            self.pass_browser.setText(
                f"No passes ≥10° elevation in next 24h for Observer ({self.obs_lat.value():.2f}°, {self.obs_lon.value():.2f}°)."
            )
            return

        nxt = self._cached_passes[0]
        r_sky = 90.0 - nxt["el_track"]
        az_rad = np.radians(nxt["az_track"])
        self._sky_pass_curve.setData(r_sky * np.sin(az_rad), r_sky * np.cos(az_rad))

        lines = [
            f"Upcoming 24h Passes (Observer {self.obs_lat.value():.2f}°, {self.obs_lon.value():.2f}° | SGP4 + WGS-84):"
        ]
        for idx, p_info in enumerate(self._cached_passes[:6], start=1):
            aos_s = datetime.fromtimestamp(p_info["aos_ts"], tz=timezone.utc).strftime("%H:%M:%S")
            tca_s = datetime.fromtimestamp(p_info["tca_ts"], tz=timezone.utc).strftime("%H:%M:%S")
            los_s = datetime.fromtimestamp(p_info["los_ts"], tz=timezone.utc).strftime("%H:%M:%S")
            lines.append(
                f"#{idx}  AOS {aos_s}Z (Az {p_info['aos_az_deg']:5.1f}°) → "
                f"MaxEl {p_info['max_el_deg']:4.1f}° @ {tca_s}Z ({p_info['min_range_km']:.0f} km) → "
                f"LOS {los_s}Z  |  UHF Doppler ±{p_info['peak_doppler_uhf_khz']:.2f} kHz"
            )
        self.pass_browser.setText("\n".join(lines))

    def _fetch_live_tle(self):
        norad = self._tle["norad_id"] if self._tle else "25544"
        cat_id, ok = QtWidgets.QInputDialog.getText(
            self, "Fetch Live TLE (CelesTrak)", "NORAD Catalog Number (e.g. 25544 for ISS, 20580 for HST):", text=str(norad)
        )
        if not ok or not cat_id.strip():
            return
        self.fetch_tle_btn.setEnabled(False)
        self.fetch_tle_btn.setText("Fetching...")

        def _do_fetch():
            return fetch_celestrak_tle(cat_id.strip())

        def _on_ok(res, elapsed):
            self.fetch_tle_btn.setEnabled(True)
            self.fetch_tle_btn.setText("Fetch CelesTrak")
            name, l1, l2 = res
            self.preset_combo.blockSignals(True)
            self.preset_combo.setCurrentText("Custom TLE")
            self.preset_combo.blockSignals(False)
            self.tle_line1.setText(l1)
            self.tle_line2.setText(l2)
            self._apply_tle_inputs()
            notify_task_finished(self, "Live TLE Updated", f"Loaded fresh CelesTrak TLE for {name}.", elapsed, dark=self.dark, force=True)

        def _on_fail(exc):
            self.fetch_tle_btn.setEnabled(True)
            self.fetch_tle_btn.setText("Fetch CelesTrak")
            QtWidgets.QMessageBox.warning(self, "CelesTrak Fetch Failed", f"Could not fetch live TLE:\n{exc}")

        self._fetch_worker = BackgroundTask(_do_fetch, parent=self)
        self._fetch_worker.finished_ok.connect(_on_ok)
        self._fetch_worker.failed.connect(_on_fail)
        self._fetch_worker.start()

    def set_theme(self, dark: bool):
        self.dark = dark
        self._apply_theme_styles()
        self._setup_plot_items()
        self._render_live_frame()

    def _on_preset_changed(self, name: str):
        if name in TLE_PRESETS:
            self._load_preset(name)

    def _load_preset(self, name: str):
        l1, l2 = TLE_PRESETS[name]
        self.tle_line1.setText(l1)
        self.tle_line2.setText(l2)
        self._apply_tle_inputs()

    def _apply_tle_inputs(self):
        try:
            self._tle = parse_tle(self.tle_line1.text(), self.tle_line2.text())
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Invalid TLE", str(exc))
            return
        self._sync_now()

    def _on_mode_changed(self, idx: int):
        self._view_mode = "SKY" if idx == 2 else ("3D" if idx == 1 else "2D")
        self.view_stack.setCurrentIndex(idx)
        if self._view_mode == "SKY":
            self._refresh_passes()
        self._render_live_frame()

    def _toggle_play(self):
        self._playing = not self._playing
        self._last_wall = time.monotonic()
        self.play_btn.setText("Pause" if self._playing else "Resume")

    def _warp_factor(self) -> float:
        txt = self.warp_combo.currentText().split()[0].replace("x", "")
        try:
            return float(txt)
        except ValueError:
            return 1.0

    def _sync_now(self):
        self._sim_offset_sec = 0.0
        self._last_wall = time.monotonic()
        self._start_ts = time.time()
        self._hist_t.clear()
        self._hist_alt.clear()
        self._hist_vel.clear()
        self._refresh_passes()
        self._render_live_frame()

    def _tick(self):
        if not self._playing or not self.isVisible() or self._tle is None:
            return
        now_m = time.monotonic()
        dt = now_m - self._last_wall
        self._last_wall = now_m
        warp = self._warp_factor()
        if warp != 1.0:
            self._sim_offset_sec += dt * (warp - 1.0)
        self._render_live_frame()

    def _render_live_frame(self):
        if self._tle is None:
            return

        now_ts = time.time() + self._sim_offset_sec
        period = self._tle["period"]
        half_win = period * 0.5

        # 1 full orbit centered on live "now" (past half + future half)
        n_pts = 301
        times_abs = np.linspace(now_ts - half_win, now_ts + half_win, n_pts)
        res = propagate_tle_ecef(self._tle, times_abs)

        mid = n_pts // 2
        cur_lat = float(res["lat"][mid])
        cur_lon = float(res["lon"][mid])
        cur_alt = float(res["alt"][mid])
        cur_vel = float(res["speed"][mid])

        elapsed_min = (now_ts - self._start_ts) / 60.0
        self._hist_t.append(elapsed_min)
        self._hist_alt.append(cur_alt)
        self._hist_vel.append(cur_vel)

        utc_dt = datetime.fromtimestamp(now_ts, tz=timezone.utc)
        self.telemetry_label.setText(
            f"NORAD #{self._tle['norad_id']}  |  UTC: {utc_dt.strftime('%Y-%m-%d %H:%M:%S')}  |  "
            f"Lat: {cur_lat:+6.2f}°  |  Lon: {cur_lon:+7.2f}°  |  "
            f"Alt: {cur_alt:7.1f} km  |  Speed: {cur_vel:5.2f} km/s  |  "
            f"Period: {period / 60.0:6.1f} min  |  Incl: {self._tle['incl']:.2f}°"
        )

        t_arr = np.fromiter(self._hist_t, dtype=np.float64)
        self._alt_curve.setData(t_arr, np.fromiter(self._hist_alt, dtype=np.float64))
        self._vel_curve.setData(t_arr, np.fromiter(self._hist_vel, dtype=np.float64))

        if self._view_mode == "2D":
            term_lon, term_lat = _solar_terminator(utc_dt)
            self._term_curve.setData(term_lon, term_lat)

            p_lon, p_lat = split_antimeridian(res["lon"][: mid + 1], res["lat"][: mid + 1])
            f_lon, f_lat = split_antimeridian(res["lon"][mid:], res["lat"][mid:])
            self._past_curve.setData(p_lon, p_lat)
            self._future_curve.setData(f_lon, f_lat)

            fp_lon, fp_lat = _footprint_circle(cur_lat, cur_lon, cur_alt)
            self._footprint_curve.setData(fp_lon, fp_lat)
            self._sat_marker.setData([cur_lon], [cur_lat])
        elif self._view_mode == "SKY":
            az_now, el_now, _ = observer_look_angles(
                res["ecef"][mid : mid + 1], float(self.obs_lat.value()), float(self.obs_lon.value())
            )
            if float(el_now[0]) >= 0.0:
                r_pt = 90.0 - float(el_now[0])
                a_rad = radians(float(az_now[0]))
                self._sky_live_marker.setData([r_pt * sin(a_rad)], [r_pt * cos(a_rad)])
            else:
                self._sky_live_marker.setData([], [])
        else:
            if self.follow_check.isChecked():
                self.globe_3d.lon0 = cur_lon
                self.globe_3d.lat0 = float(np.clip(cur_lat * 0.65, -75.0, 75.0))
            self.globe_3d.set_tracks(
                [
                    {
                        "ecef": res["ecef"][: mid + 1],
                        "color": "#FFA500",
                        "width": 2.0,
                        "marker_idx": None,
                    },
                    {
                        "ecef": res["ecef"][mid:],
                        "color": "#FF5252",
                        "width": 2.6,
                        "marker_idx": 0,
                        "marker_color": "#FFFFFF",
                        "marker_size": 13,
                    },
                ],
                auto_view=False,
            )

    def _export_snapshot(self):
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save Live Satellite View as PNG", "live_satellite.png", "PNG Files (*.png)"
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".png"):
            file_path += ".png"
        self.grab().save(file_path, "PNG")
        QtWidgets.QMessageBox.information(self, "Saved", f"Live view saved to:\n{file_path}")

    def stop_animation(self):
        self._playing = False
        if self._timer.isActive():
            self._timer.stop()

    def closeEvent(self, event):
        self.stop_animation()
        super().closeEvent(event)
