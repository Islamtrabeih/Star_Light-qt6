"""Native PyQt6 + PyQtGraph plotting engine for Star-Light (zero Plotly, zero SciPy)."""

from __future__ import annotations

import os
from datetime import datetime
import numpy as np

from PyQt6 import QtCore, QtWidgets, sip
import pyqtgraph as pg
import pyqtgraph.exporters

from methods.globe import EarthGlobe3DWidget, load_earth_texture_2d
from methods.metrics import compute_forecast_uncertainty
from orbit.tle import latlon_alt_to_ecef

pg.setConfigOptions(antialias=True)

DARK_PALETTE = {
    "background": "#0E1218",
    "foreground": "#E6EDF3",
    "title": "#FFA500",
    "axis": "#C9D1D9",
    "grid_alpha": 0.2,
    "graticule": (180, 210, 240, 65),
}

LIGHT_PALETTE = {
    "background": "#FFFFFF",
    "foreground": "#1F2937",
    "title": "#1F2937",
    "axis": "#374151",
    "grid_alpha": 0.22,
    "graticule": (255, 255, 255, 85),
}

COLOR_MAP = {
    "orange": "#FFA500",
    "turquoise": "#40E0D0",
    "magenta": "#FF4DFF",
    "firebrick": "#D9534F",
    "royalblue": "#4169E1",
    "aqua": "#00D4FF",
    "teal": "#009688",
    "darkseagreen": "#8FBC8F",
    "rebeccapurple": "#663399",
    "paleturquoise": "#AFEEEE",
}


def resolve_color(color):
    if isinstance(color, str):
        if color.startswith("rgb("):
            try:
                parts = [int(c.strip()) for c in color[4:-1].split(",")]
                return tuple(parts)
            except ValueError:
                pass
        return COLOR_MAP.get(color.lower(), color)
    return color


def _to_numeric_x(x_vals):
    seq = list(x_vals)
    if not seq:
        return np.array([], dtype=np.float64), False
    if isinstance(seq[0], datetime):
        return np.array([dt.timestamp() for dt in seq], dtype=np.float64), True
    return np.asarray(seq, dtype=np.float64), False


def split_antimeridian(lon, lat):
    """Insert NaN breaks wherever consecutive longitudes wrap across +-180 degrees."""
    lon_arr = np.asarray(lon, dtype=np.float64)
    lat_arr = np.asarray(lat, dtype=np.float64)
    if lon_arr.size < 2:
        return lon_arr, lat_arr
    lon_norm = ((lon_arr + 180.0) % 360.0) - 180.0
    jumps = np.where(np.abs(np.diff(lon_norm)) > 180.0)[0] + 1
    if jumps.size == 0:
        return lon_norm, lat_arr
    return np.insert(lon_norm, jumps, np.nan), np.insert(lat_arr, jumps, np.nan)


def _levinson_durbin_pacf(acf: np.ndarray, max_lag: int) -> np.ndarray:
    """Pure-NumPy Levinson-Durbin recursion for exact Yule-Walker PACF (no SciPy)."""
    pacf = np.zeros(max_lag + 1, dtype=np.float64)
    pacf[0] = 1.0
    if max_lag < 1:
        return pacf

    phi = np.zeros((max_lag + 1, max_lag + 1), dtype=np.float64)
    v = 1.0  # normalized variance r[0] = 1.0

    for k in range(1, max_lag + 1):
        if abs(v) < 1e-12:
            break
        num = acf[k] - np.dot(phi[k - 1, 1:k], acf[k - 1 : 0 : -1])
        kk = float(np.clip(num / v, -1.0, 1.0))
        phi[k, k] = kk
        for j in range(1, k):
            phi[k, j] = phi[k - 1, j] - kk * phi[k - 1, k - j]
        v *= max(1e-12, 1.0 - kk * kk)
        pacf[k] = kk
    return pacf


def _style_plot_item(plot_item, title: str, x_label: str, y_label: str, dark: bool, b_color: str | None = None):
    palette = DARK_PALETTE if dark else LIGHT_PALETTE
    if title:
        plot_item.setTitle(title, color=palette["title"], size="11pt")
    if y_label:
        plot_item.setLabel("left", y_label, color=palette["axis"])
    if x_label:
        plot_item.setLabel("bottom", x_label, color=palette["axis"])

    plot_item.showGrid(x=True, y=True, alpha=palette["grid_alpha"])
    for axis_name in ("left", "bottom", "top", "right"):
        ax = plot_item.getAxis(axis_name)
        if ax is not None:
            ax.setPen(pg.mkPen(palette["axis"]))
            ax.setTextPen(pg.mkPen(palette["axis"]))


def mount_graph_in_frame(frame: QtWidgets.QWidget, graph_widget: QtWidgets.QWidget):
    """Replace the active widget inside any tab's graph layout cleanly."""
    layout = frame.layout()
    if layout is None:
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(2, 2, 2, 2)

    while layout.count():
        item = layout.takeAt(0)
        old_w = item.widget()
        if old_w is not None:
            if hasattr(old_w, "stop_animation"):
                try:
                    old_w.stop_animation()
                except Exception:
                    pass
            proxy = getattr(old_w, "_crosshair_proxy", None)
            if proxy is not None:
                try:
                    proxy.disconnect()
                except Exception:
                    pass
                old_w._crosshair_proxy = None
            old_w.setParent(None)
            old_w.deleteLater()

    graph_widget.setSizePolicy(
        QtWidgets.QSizePolicy.Policy.Expanding,
        QtWidgets.QSizePolicy.Policy.Expanding,
    )
    layout.addWidget(graph_widget)
    return graph_widget


class GraphContainer(QtWidgets.QWidget):
    """Embedded PyQtGraph container with toolbar, coordinate readout, reset zoom, and PNG export."""

    def __init__(
        self,
        title: str = "",
        dark: bool = True,
        default_name: str = "graph",
        parent: QtWidgets.QWidget | None = None,
    ):
        super().__init__(parent)
        self.dark = dark
        self.default_name = default_name
        self.last_exported_png: str | None = None
        self._main_plot_item = None
        self._content_widget: QtWidgets.QWidget | None = None

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(4)

        self.toolbar = QtWidgets.QHBoxLayout()
        self.toolbar.setContentsMargins(4, 2, 4, 2)
        self.toolbar.setSpacing(6)

        self.title_label = QtWidgets.QLabel(title)
        self.title_label.setStyleSheet(
            "font-weight: 600; color: #FFA500;" if dark else "font-weight: 600; color: #1F2937;"
        )
        self.toolbar.addWidget(self.title_label)

        self.coord_label = QtWidgets.QLabel("")
        self.coord_label.setStyleSheet(
            "color: #9CA3AF; font-size: 9pt;" if dark else "color: #4B5563; font-size: 9pt;"
        )
        self.toolbar.addWidget(self.coord_label)
        self.toolbar.addStretch()

        self.extra_controls_layout = QtWidgets.QHBoxLayout()
        self.extra_controls_layout.setSpacing(4)
        self.toolbar.addLayout(self.extra_controls_layout)

        self.reset_btn = self.make_smart_button("↺", "Reset zoom to fit all data")
        self.reset_btn.clicked.connect(self.reset_view)
        self.toolbar.addWidget(self.reset_btn)

        self.export_btn = self.make_smart_button("⤓ PNG", "Export graph to PNG image")
        self.export_btn.clicked.connect(self._export_dialog)
        self.toolbar.addWidget(self.export_btn)

        root.addLayout(self.toolbar)

        self.body_layout = QtWidgets.QVBoxLayout()
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        root.addLayout(self.body_layout, stretch=1)

    @staticmethod
    def make_smart_button(label: str, tooltip: str = "") -> QtWidgets.QPushButton:
        """Create a compact, transparent-background pill button for graph toolbars."""
        btn = QtWidgets.QPushButton(label)
        btn.setProperty("graphBtn", True)
        btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        if tooltip:
            btn.setToolTip(tooltip)
        return btn

    def set_content(self, widget: QtWidgets.QWidget, main_plot_item=None):
        self._content_widget = widget
        self._main_plot_item = main_plot_item
        self.body_layout.addWidget(widget, stretch=1)

    def reset_view(self):
        if isinstance(self._content_widget, EarthGlobe3DWidget):
            self._content_widget.set_camera(20.0, 20.0, 1.0)
        elif self._main_plot_item is not None:
            self._main_plot_item.autoRange()

    def export_png(self, filepath: str | None = None) -> str:
        os.makedirs("temp", exist_ok=True)
        safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in str(self.default_name))
        target = filepath or os.path.abspath(os.path.join("temp", f"{safe_name}.png"))
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)

        exported = False
        if self._main_plot_item is not None and not isinstance(self._content_widget, EarthGlobe3DWidget):
            try:
                exporter = pg.exporters.ImageExporter(self._main_plot_item)
                exporter.parameters()["width"] = 1280
                exporter.export(target)
                exported = os.path.exists(target) and os.path.getsize(target) > 0
            except Exception:
                exported = False

        if not exported and self._content_widget is not None:
            pixmap = self._content_widget.grab()
            pixmap.save(target, "PNG")

        self.last_exported_png = target
        return target

    def _export_dialog(self):
        default_file = f"{self.default_name}.png"
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save Graph as PNG", default_file, "PNG Files (*.png)"
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".png"):
            file_path += ".png"
        saved = self.export_png(file_path)
        QtWidgets.QMessageBox.information(self, "Exported", f"Graph saved to:\n{saved}")


def _attach_crosshair(plot_item, container: GraphContainer, is_datetime: bool, dark: bool):
    pen = pg.mkPen("#94A3B8" if dark else "#64748B", width=1, style=QtCore.Qt.PenStyle.DashLine)
    vline = pg.InfiniteLine(angle=90, movable=False, pen=pen)
    hline = pg.InfiniteLine(angle=0, movable=False, pen=pen)
    plot_item.addItem(vline, ignoreBounds=True)
    plot_item.addItem(hline, ignoreBounds=True)

    def _on_move(evt):
        if sip.isdeleted(plot_item) or sip.isdeleted(container):
            return
        try:
            pos = evt[0]
            if plot_item.sceneBoundingRect().contains(pos):
                pt = plot_item.vb.mapSceneToView(pos)
                if not sip.isdeleted(vline):
                    vline.setPos(pt.x())
                if not sip.isdeleted(hline):
                    hline.setPos(pt.y())
                if is_datetime:
                    try:
                        x_str = datetime.fromtimestamp(pt.x()).strftime("%Y-%m-%d")
                    except (ValueError, OSError, OverflowError):
                        x_str = f"{pt.x():.2f}"
                else:
                    x_str = f"{pt.x():.4g}"
                if not sip.isdeleted(container.coord_label):
                    container.coord_label.setText(f"  [{x_str}  |  {pt.y():.4g}]")
        except RuntimeError:
            return

    proxy = pg.SignalProxy(plot_item.scene().sigMouseMoved, rateLimit=45, slot=_on_move)
    container._crosshair_proxy = proxy

    def _cleanup_proxy(_obj=None):
        try:
            proxy.disconnect()
        except Exception:
            pass

    container.destroyed.connect(_cleanup_proxy)


def _finalize_output(widget: GraphContainer, out: str, name: str):
    if out == "png":
        os.makedirs("images", exist_ok=True)
        widget.export_png(os.path.join("images", f"{name}.png"))
        return widget
    if out == "instant":
        widget.resize(960, 600)
        widget.show()
        return widget
    return widget


class Plot:
    """Unified PyQtGraph plotting interface with textured Earth 2D map & 3D sphere."""

    @staticmethod
    def line(
        x,
        forecast=None,
        out="widget",
        dark=False,
        title="Plot",
        x_lable="X",
        y_lable="Y",
        color="orange",
        f_color="turquoise",
        b_color="#0E1218",
        name="un_named_plot",
    ) -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        bg = b_color if dark else palette["background"]

        x_num, is_dt = _to_numeric_x(x[0])
        y_num = np.asarray(x[1], dtype=np.float64)

        container = GraphContainer(title=title, dark=dark, default_name=name)
        glw = pg.GraphicsLayoutWidget()
        glw.setBackground(bg)

        axis_items = {"bottom": pg.DateAxisItem(orientation="bottom")} if is_dt else {}
        main_plot = glw.addPlot(row=0, col=0, axisItems=axis_items)
        _style_plot_item(main_plot, "", x_lable, y_lable, dark, b_color)
        legend = main_plot.addLegend(offset=(10, 10))
        if dark:
            legend.setLabelTextColor("#E6EDF3")

        main_color = resolve_color(color)
        fc_color = resolve_color(f_color)

        main_plot.plot(
            x_num, y_num, pen=pg.mkPen(color=main_color, width=2.2), name="Observed / Series"
        )

        has_forecast = isinstance(forecast, (list, tuple)) and len(forecast) >= 2 and len(forecast[0]) > 0
        if has_forecast:
            fx_num, _ = _to_numeric_x(forecast[0])
            fy_num = np.asarray(forecast[1], dtype=np.float64)

            # Render translucent 95% confidence interval band around forecast
            if y_num.size >= 6 and fy_num.size >= 1:
                unc = compute_forecast_uncertainty(y_num, fy_num)
                lo_curve = main_plot.plot(fx_num, unc["lower_95"], pen=pg.mkPen(None))
                hi_curve = main_plot.plot(fx_num, unc["upper_95"], pen=pg.mkPen(None))
                band_brush = pg.mkBrush(64, 224, 208, 42) if dark else pg.mkBrush(13, 148, 136, 36)
                fill_item = pg.FillBetweenItem(lo_curve, hi_curve, brush=band_brush)
                fill_item.setZValue(-5)
                main_plot.addItem(fill_item)

            main_plot.plot(
                fx_num,
                fy_num,
                pen=pg.mkPen(color=fc_color, width=2.2, style=QtCore.Qt.PenStyle.DashLine),
                symbol="o",
                symbolSize=6,
                symbolBrush=fc_color,
                symbolPen=pg.mkPen(None),
                name="Forecast (±95% CI)",
            )

        if x_num.size >= 2:
            glw.nextRow()
            zoom_axis = {"bottom": pg.DateAxisItem(orientation="bottom")} if is_dt else {}
            zoom_plot = glw.addPlot(row=1, col=0, axisItems=zoom_axis)
            zoom_plot.setMaximumHeight(64)
            zoom_plot.hideAxis("left")
            zoom_plot.showGrid(x=False, y=False)
            zoom_plot.setMouseEnabled(x=False, y=False)
            zoom_plot.plot(x_num, y_num, pen=pg.mkPen(color=main_color, width=1.2))
            if has_forecast:
                zoom_plot.plot(fx_num, fy_num, pen=pg.mkPen(color=fc_color, width=1.2))

            x_min = float(x_num[0])
            x_max = float(fx_num[-1] if has_forecast else x_num[-1])
            if x_max <= x_min:
                x_max = x_min + 1.0

            region = pg.LinearRegionItem(values=[x_min, x_max], bounds=[x_min, x_max])
            region.setZValue(10)
            zoom_plot.addItem(region)

            def _update_range():
                lo, hi = region.getRegion()
                main_plot.setXRange(lo, hi, padding=0.01)

            def _update_region():
                lo, hi = main_plot.viewRange()[0]
                region.blockSignals(True)
                region.setRegion([max(x_min, lo), min(x_max, hi)])
                region.blockSignals(False)

            region.sigRegionChanged.connect(_update_range)
            main_plot.sigXRangeChanged.connect(_update_region)
            container._region = region

            def _make_range_btn(label: str, span_seconds: float | None):
                btn = GraphContainer.make_smart_button(label, f"Zoom to {label}")

                def _apply():
                    if span_seconds is None or not is_dt:
                        region.setRegion([x_min, x_max])
                    else:
                        region.setRegion([max(x_min, x_max - span_seconds), x_max])

                btn.clicked.connect(_apply)
                container.extra_controls_layout.addWidget(btn)

            if is_dt:
                _make_range_btn("6M", 183 * 86400)
                _make_range_btn("1Y", 365 * 86400)
                _make_range_btn("5Y", 5 * 365 * 86400)
                _make_range_btn("All", None)

        _attach_crosshair(main_plot, container, is_dt, dark)
        container.set_content(glw, main_plot)
        return _finalize_output(container, out, name)

    @staticmethod
    def scatter(
        x,
        forecast=None,
        out="widget",
        dark=False,
        title="Scatter Plot",
        x_lable="X",
        y_lable="Y",
        color="orange",
        f_color="magenta",
        b_color="#0E1218",
        name="un_named_plot",
    ) -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        bg = b_color if dark else palette["background"]

        x_num, is_dt = _to_numeric_x(x[0])
        y_num = np.asarray(x[1], dtype=np.float64)

        container = GraphContainer(title=title, dark=dark, default_name=name)
        axis_items = {"bottom": pg.DateAxisItem(orientation="bottom")} if is_dt else {}
        pw = pg.PlotWidget(axisItems=axis_items)
        pw.setBackground(bg)
        _style_plot_item(pw.getPlotItem(), "", x_lable, y_lable, dark, b_color)
        pw.addLegend(offset=(10, 10))

        pw.plot(
            x_num, y_num, pen=None, symbol="o", symbolSize=7,
            symbolBrush=resolve_color(color), symbolPen=pg.mkPen(None), name="Data",
        )
        if isinstance(forecast, (list, tuple)) and len(forecast) >= 2 and len(forecast[0]) > 0:
            fx_num, _ = _to_numeric_x(forecast[0])
            fy_num = np.asarray(forecast[1], dtype=np.float64)
            pw.plot(
                fx_num, fy_num, pen=None, symbol="s", symbolSize=8,
                symbolBrush=resolve_color(f_color), symbolPen=pg.mkPen(None), name="Forecast",
            )

        _attach_crosshair(pw.getPlotItem(), container, is_dt, dark)
        container.set_content(pw, pw.getPlotItem())
        return _finalize_output(container, out, name)

    @staticmethod
    def draw_2d_earth_map(plot_item, dark: bool):
        """Render the real Earth globe texture (`pyqtgraph/earth2.jpg`) as a 2D map backdrop."""
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        plot_item.setLimits(xMin=-180, xMax=180, yMin=-90, yMax=90)
        plot_item.setXRange(-180, 180, padding=0.0)
        plot_item.setYRange(-90, 90, padding=0.0)

        tex = load_earth_texture_2d(1440)
        if tex is not None:
            bg_item = pg.ImageItem(tex)
            bg_item.setRect(QtCore.QRectF(-180.0, -90.0, 360.0, 180.0))
            bg_item.setZValue(-100)
            plot_item.addItem(bg_item)

        # Subtle lat/lon graticule overlay
        grat_pen = pg.mkPen(palette["graticule"], width=0.8, style=QtCore.Qt.PenStyle.DotLine)
        for lon in range(-150, 180, 30):
            line = pg.PlotCurveItem([lon, lon], [-90, 90], pen=grat_pen)
            line.setZValue(-50)
            plot_item.addItem(line)
        for lat in range(-60, 90, 30):
            line = pg.PlotCurveItem([-180, 180], [lat, lat], pen=grat_pen)
            line.setZValue(-50)
            plot_item.addItem(line)

    @staticmethod
    def orbit(
        coords,
        out="widget",
        mode="2D",
        dark=False,
        title="Orbit Groundtrack",
        color="orange",
        b_color="#0E1218",
        name="orbit_plot",
        altitude=None,
    ) -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        bg = b_color if dark else palette["background"]
        is_3d = isinstance(mode, str) and "3D" in mode.upper()

        lon = np.asarray(coords[0], dtype=np.float64)
        lat = np.asarray(coords[1], dtype=np.float64)

        container = GraphContainer(title=title, dark=dark, default_name=name)

        if is_3d:
            alt_arr = np.asarray(altitude, dtype=np.float64) if altitude is not None else np.full_like(lon, 450.0)
            ecef = latlon_alt_to_ecef(lon, lat, alt_arr)
            globe = EarthGlobe3DWidget(dark=dark, resolution=340)
            globe.set_camera(float(lon[-1]) if lon.size else 20.0, float(lat[-1]) * 0.5 if lat.size else 20.0)
            globe.set_tracks(
                [{"ecef": ecef, "color": resolve_color(color), "width": 2.6, "marker_color": "#A2E4B8"}],
                auto_view=True,
            )
            container.coord_label.setText("  Drag globe to rotate • Scroll to zoom")
            container.set_content(globe, globe.plot_item)
        else:
            pw = pg.PlotWidget()
            pw.setBackground(bg)
            plot_item = pw.getPlotItem()
            _style_plot_item(plot_item, "", "Longitude (deg)", "Latitude (deg)", dark, b_color)
            Plot.draw_2d_earth_map(plot_item, dark)
            s_lon, s_lat = split_antimeridian(lon, lat)
            plot_item.plot(
                s_lon, s_lat, pen=pg.mkPen(resolve_color(color), width=2.4), connect="finite", name="Groundtrack"
            )
            if lon.size > 0:
                last_lon = ((float(lon[-1]) + 180.0) % 360.0) - 180.0
                last_lat = float(lat[-1])
                plot_item.plot(
                    [last_lon], [last_lat], pen=None, symbol="o", symbolSize=12,
                    symbolBrush="#A2E4B8", symbolPen=pg.mkPen("#FFFFFF", width=1.6), name="Satellite",
                )
            _attach_crosshair(plot_item, container, False, dark)
            container.set_content(pw, plot_item)

        return _finalize_output(container, out, name)

    @staticmethod
    def debris(
        sat_coords,
        debris_tracks: list[dict],
        out="widget",
        mode="2D",
        dark=False,
        title="Orbital Debris Proximity Map",
        b_color="#0E1218",
        name="debris_plot",
        sat_alt=450.0,
    ) -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        bg = b_color if dark else palette["background"]
        is_3d = isinstance(mode, str) and "3D" in mode.upper()

        debris_colors = [
            "#FF6B6B", "#4ECDC4", "#FFE66D", "#C77DFF", "#56CFE1",
            "#FF9F1C", "#80ED99", "#F72585", "#72EFDD", "#F4A261",
        ]

        container = GraphContainer(title=title, dark=dark, default_name=name)

        if is_3d:
            globe = EarthGlobe3DWidget(dark=dark, resolution=340)
            tracks_3d = []
            for idx, deb in enumerate(debris_tracks):
                alt_d = deb.get("alt", sat_alt)
                tracks_3d.append({
                    "ecef": latlon_alt_to_ecef(deb["lon"], deb["lat"], alt_d),
                    "color": debris_colors[idx % len(debris_colors)],
                    "width": 1.3,
                    "marker_size": 8,
                    "marker_color": debris_colors[idx % len(debris_colors)],
                })
            tracks_3d.append({
                "ecef": latlon_alt_to_ecef(sat_coords[0], sat_coords[1], sat_alt),
                "color": "#FFA500",
                "width": 2.8,
                "marker_size": 13,
                "marker_color": "#A2E4B8",
            })
            globe.set_tracks(tracks_3d, auto_view=True)
            container.coord_label.setText("  Drag globe to rotate • Scroll to zoom")
            container.set_content(globe, globe.plot_item)
        else:
            pw = pg.PlotWidget()
            pw.setBackground(bg)
            plot_item = pw.getPlotItem()
            _style_plot_item(plot_item, "", "Longitude (deg)", "Latitude (deg)", dark, b_color)
            Plot.draw_2d_earth_map(plot_item, dark)
            legend = plot_item.addLegend(offset=(10, 10))
            if dark:
                legend.setLabelTextColor("#E6EDF3")

            for idx, deb in enumerate(debris_tracks):
                c = debris_colors[idx % len(debris_colors)]
                dlon, dlat = split_antimeridian(deb["lon"], deb["lat"])
                plot_item.plot(
                    dlon, dlat, pen=pg.mkPen(c, width=1.3, style=QtCore.Qt.PenStyle.DashLine),
                    connect="finite", name=deb.get("name", f"Debris {idx+1}") if idx < 8 else None,
                )
                if len(deb["lon"]) > 0:
                    last_lo = ((float(deb["lon"][-1]) + 180.0) % 360.0) - 180.0
                    plot_item.plot(
                        [last_lo], [float(deb["lat"][-1])], pen=None,
                        symbol="t", symbolSize=8, symbolBrush=c, symbolPen=pg.mkPen(None),
                    )

            slon, slat = split_antimeridian(sat_coords[0], sat_coords[1])
            plot_item.plot(slon, slat, pen=pg.mkPen("#FFA500", width=2.8), connect="finite", name="Satellite")
            if len(sat_coords[0]) > 0:
                last_lo = ((float(sat_coords[0][-1]) + 180.0) % 360.0) - 180.0
                plot_item.plot(
                    [last_lo], [float(sat_coords[1][-1])], pen=None,
                    symbol="o", symbolSize=13, symbolBrush="#A2E4B8", symbolPen=pg.mkPen("#FFFFFF", width=1.6),
                )
            _attach_crosshair(plot_item, container, False, dark)
            container.set_content(pw, plot_item)

        return _finalize_output(container, out, name)

    @staticmethod
    def drag(drag_data, rarp, out="widget", dark=False, title="Orbit Drag Decay", name="orbit_drag") -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        container = GraphContainer(title=title or "Orbit Drag Decay", dark=dark, default_name=name or "orbit_drag")
        glw = pg.GraphicsLayoutWidget()
        glw.setBackground(palette["background"])

        p1 = glw.addPlot(row=0, col=0)
        _style_plot_item(p1, "Orbital Spiral (km)", "X (km)", "Y (km)", dark)
        p1.setAspectLocked(True)

        r = np.asarray(drag_data[0], dtype=np.float64)
        theta = np.radians(np.asarray(drag_data[1], dtype=np.float64))
        p1.plot(r * np.cos(theta), r * np.sin(theta), pen=pg.mkPen("#FFA500", width=1.8), name="Trajectory")

        earth_ang = np.linspace(0, 2 * np.pi, 180)
        p1.plot(6378.0 * np.cos(earth_ang), 6378.0 * np.sin(earth_ang), pen=pg.mkPen("#00D4FF", width=2.0), name="Earth")

        p2 = glw.addPlot(row=0, col=1)
        _style_plot_item(p2, "Apogee & Perigee Decay", "Revolutions", "Radius (km)", dark)
        p2.addLegend(offset=(10, 10))
        if rarp and len(rarp[0]) > 0:
            idx = np.arange(len(rarp[0]))
            p2.plot(idx, rarp[0], pen=pg.mkPen("#00BFA5", width=2.2), name="Apogee")
            p2.plot(idx, rarp[1], pen=pg.mkPen("#8FBC8F", width=2.2), name="Perigee")
        else:
            p2.plot(np.arange(len(r)), r, pen=pg.mkPen("#FFA500", width=2.0), name="Radius")

        container.set_content(glw, p1)
        return _finalize_output(container, out, name or "orbit_drag")

    @staticmethod
    def lifetime_decay(
        days, altitudes, out="widget", dark=False, title="Orbital Altitude Decay", name="lifetime_decay"
    ) -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        container = GraphContainer(title=title, dark=dark, default_name=name)
        pw = pg.PlotWidget()
        pw.setBackground(palette["background"])
        plot_item = pw.getPlotItem()
        _style_plot_item(plot_item, "", "Time (days)", "Altitude (km)", dark)
        plot_item.addLegend(offset=(10, 10))

        plot_item.plot(
            np.asarray(days, dtype=np.float64),
            np.asarray(altitudes, dtype=np.float64),
            pen=pg.mkPen("#FFA500", width=2.5),
            name="Satellite Altitude",
        )
        plot_item.addItem(
            pg.InfiniteLine(
                pos=100.0,
                angle=0,
                pen=pg.mkPen("#EF4444", width=1.5, style=QtCore.Qt.PenStyle.DashLine),
                label="Re-entry (100 km)",
                labelOpts={"color": "#EF4444"},
            )
        )
        _attach_crosshair(plot_item, container, False, dark)
        container.set_content(pw, plot_item)
        return _finalize_output(container, out, name)

    @staticmethod
    def acf_pacf(data, max_lag, out="widget", dark=False, title="ACF & PACF") -> GraphContainer:
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        arr = np.asarray(data, dtype=np.float64).ravel()
        n = len(arr)
        max_lag = max(1, min(int(max_lag), n - 2))

        centered = arr - np.mean(arr)
        var = float(np.dot(centered, centered)) / n
        if var < 1e-15:
            acf = np.ones(max_lag + 1, dtype=np.float64)
        else:
            full_corr = np.correlate(centered, centered, mode="full")[n - 1 : n + max_lag]
            denom = var * (n - np.arange(max_lag + 1))
            acf = full_corr / np.maximum(denom, 1e-15)
            acf[0] = 1.0

        pacf = _levinson_durbin_pacf(acf, max_lag)
        lags = np.arange(max_lag + 1, dtype=np.float64)
        ci = 1.96 / np.sqrt(n)

        container = GraphContainer(title=title, dark=dark, default_name="correlation")
        glw = pg.GraphicsLayoutWidget()
        glw.setBackground(palette["background"])

        def _add_stem_panel(row_idx: int, panel_title: str, y_label: str, vals: np.ndarray, col: str):
            p = glw.addPlot(row=row_idx, col=0)
            _style_plot_item(p, panel_title, "Lag", y_label, dark)
            stem_x = np.repeat(lags, 2)
            stem_y = np.zeros(2 * len(lags), dtype=np.float64)
            stem_y[1::2] = vals
            p.plot(stem_x, stem_y, pen=pg.mkPen(col, width=2.0), connect="pairs")
            p.plot(lags, vals, pen=None, symbol="o", symbolSize=6, symbolBrush=col, symbolPen=pg.mkPen(None))
            ci_pen = pg.mkPen("#94A3B8", width=1.1, style=QtCore.Qt.PenStyle.DashLine)
            p.addItem(pg.InfiniteLine(pos=ci, angle=0, pen=ci_pen))
            p.addItem(pg.InfiniteLine(pos=-ci, angle=0, pen=ci_pen))
            p.addItem(pg.InfiniteLine(pos=0.0, angle=0, pen=pg.mkPen(palette["axis"], width=0.8)))
            return p

        p_acf = _add_stem_panel(0, "Autocorrelation (ACF)", "ACF", acf, "#FFA500")
        p_pacf = _add_stem_panel(1, "Partial Autocorrelation (PACF)", "PACF", pacf, "#D9534F")
        p_pacf.setXLink(p_acf)

        container.set_content(glw, p_acf)
        return _finalize_output(container, out, "correlation")

    @staticmethod
    def decompose(
        data,
        seasonal_period=132,
        method="additive",
        out="widget",
        dark=False,
        title="Time Series Decomposition",
        b_color="#0E1218",
    ):
        arr = np.asarray(data, dtype=np.float64).ravel()
        if arr.ndim != 1:
            raise ValueError("Input data must be 1D time series")
        n = len(arr)
        seasonal_period = int(seasonal_period)
        if seasonal_period < 2 or seasonal_period > n // 2:
            raise ValueError(f"Invalid seasonal period ({seasonal_period}) for series of length {n}")

        pad_left = seasonal_period // 2
        pad_right = seasonal_period - 1 - pad_left
        padded = np.pad(arr, (pad_left, pad_right), mode="reflect")
        kernel = np.ones(seasonal_period, dtype=np.float64) / seasonal_period
        trend = np.convolve(padded, kernel, mode="valid")[:n]

        detrended = (arr - trend) if method == "additive" else (arr / (trend + 1e-8))
        seasonal = np.array([np.nanmean(detrended[i::seasonal_period]) for i in range(seasonal_period)])
        if method == "additive":
            seasonal -= np.nanmean(seasonal)
            seasonal_ts = np.tile(seasonal, n // seasonal_period + 1)[:n]
            resid = arr - trend - seasonal_ts
        else:
            mean_s = np.nanmean(seasonal)
            seasonal /= mean_s if abs(mean_s) > 1e-12 else 1.0
            seasonal_ts = np.tile(seasonal, n // seasonal_period + 1)[:n]
            resid = arr / (trend * seasonal_ts + 1e-8)

        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        bg = b_color if dark else palette["background"]
        time_index = np.arange(n, dtype=np.float64)

        container = GraphContainer(
            title=f"{title} (Period: {seasonal_period} | {method.capitalize()})",
            dark=dark,
            default_name="decompose",
        )
        glw = pg.GraphicsLayoutWidget()
        glw.setBackground(bg)

        panels = [
            ("Original Data", arr, "#4169E1"),
            ("Trend Component", trend, "#9CA3AF"),
            ("Seasonal Component", seasonal_ts, "#FFA500"),
            ("Residuals", resid, "#D9534F"),
        ]
        first_plot = None
        for idx, (label, values, col) in enumerate(panels):
            p = glw.addPlot(row=idx, col=0)
            _style_plot_item(p, label, "Index" if idx == 3 else "", "", dark, b_color)
            p.plot(time_index, values, pen=pg.mkPen(col, width=1.8))
            if first_plot is None:
                first_plot = p
            else:
                p.setXLink(first_plot)

        container.set_content(glw, first_plot)
        widget = _finalize_output(container, out, "decompose")
        if out == "metadata":
            return {"trend": trend, "seasonal": seasonal_ts, "resid": resid, "seasonal_pattern": seasonal}, widget
        return widget

    @staticmethod
    def maneuver(
        maneuver_data: dict,
        out="widget",
        dark=False,
        title="Orbital Maneuver",
        name="maneuver_plot",
    ) -> GraphContainer:
        """Plot 2D orbital transfer trajectories and burn points around Earth using PyQtGraph."""
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        container = GraphContainer(title=title, dark=dark, default_name=name)
        pw = pg.PlotWidget()
        pw.setBackground(palette["background"])
        pi = pw.getPlotItem()
        _style_plot_item(pi, "", "X (km)", "Y (km)", dark)
        pi.setAspectLocked(True)
        legend = pi.addLegend(offset=(10, 10))
        if dark:
            legend.setLabelTextColor("#E6EDF3")

        # Draw Earth disc
        ang = np.linspace(0, 2 * np.pi, 180)
        ex, ey = 6378.0 * np.cos(ang), 6378.0 * np.sin(ang)
        earth = pg.PlotCurveItem(
            ex, ey,
            pen=pg.mkPen("#38BDF8", width=2.0),
            brush=pg.mkBrush((25, 95, 165, 110)),
            fillLevel=0.0,
            name="Earth (6378 km)",
        )
        pi.addItem(earth)

        for curve in maneuver_data.get("curves", []):
            style = QtCore.Qt.PenStyle.DashLine if curve.get("dash") else QtCore.Qt.PenStyle.SolidLine
            pi.plot(
                curve["x"],
                curve["y"],
                pen=pg.mkPen(curve.get("color", "#FFA500"), width=curve.get("width", 2.2), style=style),
                name=curve.get("name"),
            )

        for idx, burn in enumerate(maneuver_data.get("burns", [])):
            pi.plot(
                [burn["x"]],
                [burn["y"]],
                pen=None,
                symbol="star",
                symbolSize=14,
                symbolBrush="#FF5252",
                symbolPen=pg.mkPen("#FFFFFF", width=1.4),
                name=burn.get("label") if idx < 3 else None,
            )

        _attach_crosshair(pi, container, False, dark)
        container.set_content(pw, pi)
        return _finalize_output(container, out, name)

    @staticmethod
    def perturbation(
        pert_data: dict,
        out="widget",
        dark=False,
        title="Orbital Perturbations",
        name="perturbation_plot",
    ) -> GraphContainer:
        """4-panel linked PyQtGraph visualization for Oblateness (J2–J6) & Drag + Oblateness."""
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        container = GraphContainer(title=title, dark=dark, default_name=name)
        glw = pg.GraphicsLayoutWidget()
        glw.setBackground(palette["background"])

        days = np.asarray(pert_data["days"], dtype=np.float64)
        sma_alt = np.asarray(pert_data["sma"], dtype=np.float64) - 6378.137
        panels = [
            ("Mean Altitude / SMA − Re (km)", "Alt (km)", sma_alt, "#FFA500"),
            ("Eccentricity (e)", "e", np.asarray(pert_data["ecc"], dtype=np.float64), "#40E0D0"),
            ("RAAN Precession Ω (deg)", "Ω (deg)", np.asarray(pert_data["raan"], dtype=np.float64), "#80ED99"),
            ("Argument of Perigee ω (deg)", "ω (deg)", np.asarray(pert_data["argp"], dtype=np.float64), "#ED6EA0"),
        ]

        first_plot = None
        for idx, (p_title, y_lbl, vals, col) in enumerate(panels):
            row, col_i = divmod(idx, 2)
            p = glw.addPlot(row=row, col=col_i)
            _style_plot_item(p, p_title, "Time (days)", y_lbl, dark)
            p.plot(days, vals, pen=pg.mkPen(col, width=2.0))
            if first_plot is None:
                first_plot = p
            else:
                p.setXLink(first_plot)

        container.set_content(glw, first_plot)
        return _finalize_output(container, out, name)

    @staticmethod
    def altitude_profile(
        profile_data: dict,
        out="widget",
        dark=True,
        title="NRLMSISE-00 Vertical Altitude Profile (100–1000 km)",
        name="altitude_profile",
    ) -> GraphContainer:
        """4-panel vertical atmospheric profile (Log10 Density Day/Night, Temp, Scale Height, Mean Mol. Mass)."""
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        container = GraphContainer(title=title, dark=dark, default_name=name)
        glw = pg.GraphicsLayoutWidget()
        glw.setBackground(palette["background"])

        alts = np.asarray(profile_data["altitudes"], dtype=np.float64)

        # Panel 1: Log10 Mass Density (Selected LST vs 14:00 Day Bulge vs 04:00 Night Min)
        p1 = glw.addPlot(row=0, col=0)
        _style_plot_item(p1, "Log10 Mass Density (g/cm³)", "Altitude (km)", "log10(ρ)", dark)
        leg1 = p1.addLegend(offset=(8, 8))
        if dark:
            leg1.setLabelTextColor("#E6EDF3")
        p1.plot(alts, np.log10(profile_data["rho_day"]), pen=pg.mkPen("#FBB03B", width=1.8, style=QtCore.Qt.PenStyle.DashLine), name="14:00 LST (Day)")
        p1.plot(alts, np.log10(profile_data["rho"]), pen=pg.mkPen("#40E0D0", width=2.4), name=f"{profile_data['lst_hour']:.0f}:00 LST")
        p1.plot(alts, np.log10(profile_data["rho_night"]), pen=pg.mkPen("#94A3B8", width=1.8, style=QtCore.Qt.PenStyle.DotLine), name="04:00 LST (Night)")

        # Panel 2: Kinetic Temperature (Day vs Night)
        p2 = glw.addPlot(row=0, col=1)
        _style_plot_item(p2, "Thermospheric Temperature (K)", "Altitude (km)", "T (K)", dark)
        p2.plot(alts, profile_data["temp_day"], pen=pg.mkPen("#FBB03B", width=1.8, style=QtCore.Qt.PenStyle.DashLine))
        p2.plot(alts, profile_data["temp"], pen=pg.mkPen("#ED6EA0", width=2.4))
        p2.plot(alts, profile_data["temp_night"], pen=pg.mkPen("#94A3B8", width=1.8, style=QtCore.Qt.PenStyle.DotLine))
        p2.setXLink(p1)

        # Panel 3: Atmospheric Scale Height H (km)
        p3 = glw.addPlot(row=1, col=0)
        _style_plot_item(p3, "Atmospheric Scale Height H (km)", "Altitude (km)", "H (km)", dark)
        p3.plot(alts, profile_data["scale_height"], pen=pg.mkPen("#80ED99", width=2.2))
        p3.setXLink(p1)

        # Panel 4: Mean Molecular Weight (g/mol)
        p4 = glw.addPlot(row=1, col=1)
        _style_plot_item(p4, "Mean Molecular Weight M̄ (g/mol)", "Altitude (km)", "M̄ (g/mol)", dark)
        p4.plot(alts, profile_data["mean_mol_mass"], pen=pg.mkPen("#FFA500", width=2.2))
        p4.setXLink(p1)

        container.set_content(glw, p1)
        return _finalize_output(container, out, name)

    @staticmethod
    def propagate(
        coords,
        delay=5,
        out="widget",
        mode="2D",
        dark=False,
        title="Live Satellite Propagation",
        color="orange",
        b_color="#0E1218",
        name="propagate",
        altitude=None,
    ):
        from methods.live_satellite import LiveTrackPlayer

        player = LiveTrackPlayer(
            lon=coords[0],
            lat=coords[1],
            altitude=altitude,
            delay_sec=delay,
            title=title,
            mode=mode,
            dark=dark,
            color=color,
            b_color=b_color,
        )
        return _finalize_output(player, out, name)
