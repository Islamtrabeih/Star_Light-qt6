"""Earth globe texture loader (pure PyQt6 QImage, zero Pillow) & 3D textured sphere renderer."""

from __future__ import annotations

import os
from functools import lru_cache
import numpy as np

from PyQt6 import QtCore, QtGui, QtWidgets
import pyqtgraph as pg

from methods.constants import Re

# Candidate paths for the equirectangular Earth globe image inside paints/
_EARTH_IMAGE_CANDIDATES = (
    "paints/earth.jpg",
    "paints/earth2.jpg",
    "pyqtgraph/earth2.jpg",
    "pyqtgraph/earth.jpg",
)


def find_earth_texture() -> str | None:
    """Locate the Earth texture image in the project's paints/ folder."""
    for rel in _EARTH_IMAGE_CANDIDATES:
        if os.path.isfile(rel):
            return rel
        full = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)
        if os.path.isfile(full):
            return full
    return None


def qimage_to_rgba(qimg: QtGui.QImage) -> np.ndarray:
    """Convert a QImage into a contiguous (H, W, 4) uint8 RGBA NumPy array."""
    img = qimg.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()
    return arr


@lru_cache(maxsize=4)
def load_earth_texture_2d(max_width: int = 1440) -> np.ndarray | None:
    """Load the Earth map oriented for PyQtGraph ImageItem(axisOrder='row-major' or default).

    Returns an array formatted for default PyQtGraph ImageItem (W, H, 4) with y=0 at South Pole
    and x=0 at lon=-180 so `setRect(QRectF(-180, -90, 360, 180))` aligns continents accurately.
    """
    path = find_earth_texture()
    if path is None:
        return None
    qimg = QtGui.QImage(path)
    if qimg.isNull():
        return None
    if qimg.width() > max_width:
        qimg = qimg.scaledToWidth(max_width, QtCore.Qt.TransformationMode.SmoothTransformation)
    rgba = qimage_to_rgba(qimg)  # (H, W, 4), row 0 = North (+90), col 0 = -180
    # Flip vertically so row 0 = South (-90), then transpose to (W, H, 4) for PyQtGraph default col-major
    return np.ascontiguousarray(rgba[::-1, :, :].transpose(1, 0, 2))


@lru_cache(maxsize=4)
def load_earth_texture_sphere(width: int = 1024, height: int = 512) -> np.ndarray | None:
    """Load the equirectangular Earth texture as (H, W, 3) float32/uint8 RGB for 3D sphere warping."""
    path = find_earth_texture()
    if path is None:
        return None
    qimg = QtGui.QImage(path)
    if qimg.isNull():
        return None
    qimg = qimg.scaled(
        width,
        height,
        QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
        QtCore.Qt.TransformationMode.SmoothTransformation,
    )
    rgba = qimage_to_rgba(qimg)  # (H, W, 4), row 0 = +90 lat, col 0 = -180 lon
    return np.ascontiguousarray(rgba[:, :, :3])


class _InteractiveGlobePlot(pg.PlotWidget):
    """PlotWidget with mouse-drag 3D globe rotation and wheel zoom."""

    rotated = QtCore.pyqtSignal(float, float)
    zoomed = QtCore.pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dragging = False
        self._last_pos = None
        self.setMouseEnabled(x=False, y=False)
        self.setMenuEnabled(False)

    def mousePressEvent(self, ev):
        if ev.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dragging = True
            self._last_pos = ev.position()
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            ev.accept()
            return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._dragging and self._last_pos is not None:
            pos = ev.position()
            dx = pos.x() - self._last_pos.x()
            dy = pos.y() - self._last_pos.y()
            self._last_pos = pos
            self.rotated.emit(float(-dx * 0.45), float(dy * 0.45))
            ev.accept()
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if ev.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dragging = False
            self._last_pos = None
            self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
            ev.accept()
            return
        super().mouseReleaseEvent(ev)

    def wheelEvent(self, ev):
        delta = ev.angleDelta().y() / 120.0
        self.zoomed.emit(float(0.9 ** delta))
        ev.accept()


class EarthGlobe3DWidget(QtWidgets.QWidget):
    """3D Textured Earth Sphere rendered via pure NumPy + PyQtGraph (zero OpenGL dependency).

    Wraps the real equirectangular Earth image (`pyqtgraph/earth2.jpg`) onto a true 3D sphere
    with limb shading, mouse drag rotation, wheel zoom, and depth-occluded 3D orbital tracks.
    """

    def __init__(self, dark: bool = True, resolution: int = 340, parent=None):
        super().__init__(parent)
        self.dark = dark
        self.res = int(resolution)
        self.lon0 = 20.0   # Camera center longitude (deg)
        self.lat0 = 20.0   # Camera center latitude (deg)
        self.zoom = 1.0    # View half-extent multiplier
        self._tracks: list[dict] = []

        # Precompute unit-disk sphere grid (x_cam right, y_cam up, z_cam toward viewer)
        lin = np.linspace(-1.0, 1.0, self.res, dtype=np.float32)
        gx, gy = np.meshgrid(lin, lin)  # gy: -1 bottom -> +1 top
        r2 = gx * gx + gy * gy
        self._mask = r2 <= 1.0
        self._x_s = gx[self._mask]
        self._y_s = gy[self._mask]
        self._z_s = np.sqrt(np.maximum(0.0, 1.0 - r2[self._mask]))

        # Directional lighting from upper-right-front + ambient fill
        lx, ly, lz = 0.42, 0.28, 0.86
        lambert = np.maximum(0.0, self._x_s * lx + self._y_s * ly + self._z_s * lz)
        # Subtle limb darkening for realistic 3D spherical depth
        self._shade = (0.32 + 0.72 * lambert) * (0.78 + 0.22 * np.power(self._z_s, 0.4))
        self._shade = np.clip(self._shade, 0.22, 1.08)[:, np.newaxis]

        self._tex = load_earth_texture_sphere(1024, 512)
        self._img_buf = np.zeros((self.res, self.res, 4), dtype=np.uint8)

        self._build_ui()
        self.render_globe()

    def _build_ui(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        self.plot_widget = _InteractiveGlobePlot(self)
        self.plot_widget.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
        self.plot_widget.rotated.connect(self._on_drag_rotate)
        self.plot_widget.zoomed.connect(self._on_zoom)

        self.plot_item = self.plot_widget.getPlotItem()
        self.plot_item.setAspectLocked(True)
        self.plot_item.hideAxis("left")
        self.plot_item.hideAxis("bottom")
        self._apply_bg()

        # Earth sphere ImageItem centered at [-1, 1] x [-1, 1]
        self.globe_item = pg.ImageItem(self._img_buf.transpose(1, 0, 2))
        self.globe_item.setRect(QtCore.QRectF(-1.0, -1.0, 2.0, 2.0))
        self.globe_item.setZValue(0)
        self.plot_item.addItem(self.globe_item)

        # Subtle atmospheric rim halo
        ang = np.linspace(0.0, 2.0 * np.pi, 160)
        self.halo_item = pg.PlotCurveItem(
            np.cos(ang) * 1.005,
            np.sin(ang) * 1.005,
            pen=pg.mkPen((90, 190, 255, 130), width=2.2),
        )
        self.halo_item.setZValue(5)
        self.plot_item.addItem(self.halo_item)

        self._overlay_items: list = []
        lay.addWidget(self.plot_widget)

    def _apply_bg(self):
        self.plot_widget.setBackground("#070B12" if self.dark else "#DCE7F3")

    def set_theme(self, dark: bool):
        self.dark = dark
        self._apply_bg()
        self.render_globe()

    def set_camera(self, lon_deg: float, lat_deg: float, zoom: float | None = None):
        self.lon0 = ((float(lon_deg) + 180.0) % 360.0) - 180.0
        self.lat0 = float(np.clip(lat_deg, -89.0, 89.0))
        if zoom is not None:
            self.zoom = float(np.clip(zoom, 0.45, 4.0))
        self.render_globe()

    def _on_drag_rotate(self, dlon: float, dlat: float):
        self.lon0 = ((self.lon0 + dlon + 180.0) % 360.0) - 180.0
        self.lat0 = float(np.clip(self.lat0 + dlat, -89.0, 89.0))
        self.render_globe()

    def _on_zoom(self, factor: float):
        self.zoom = float(np.clip(self.zoom * factor, 0.45, 4.0))
        self._update_view_range()

    def _update_view_range(self):
        max_r = 1.35
        for tr in self._tracks:
            ecef = tr.get("ecef")
            if ecef is not None and len(ecef) > 0:
                rm = float(np.max(np.linalg.norm(ecef, axis=1))) / Re
                max_r = max(max_r, min(rm * 1.12, 4.2))
        half = max_r * self.zoom
        self.plot_item.setXRange(-half, half, padding=0.0)
        self.plot_item.setYRange(-half, half, padding=0.0)

    def set_tracks(self, tracks: list[dict], auto_view: bool = False):
        """Set 3D ECEF tracks to render around the Earth sphere.

        Each track dict accepts:
          - ecef: np.ndarray of shape (N, 3) in km
          - color: hex/tuple color string
          - width: line width
          - marker_idx: index of active satellite marker (default -1, or None)
          - marker_color: hex/tuple
          - marker_size: int
          - name: optional label
        """
        self._tracks = tracks
        if auto_view:
            self._update_view_range()
        self.render_globe()

    def _camera_basis(self):
        """Orthonormal camera basis vectors (right, up, forward) in ECEF for (lon0, lat0)."""
        lam = np.radians(self.lon0)
        phi = np.radians(self.lat0)
        cl, sl = float(np.cos(lam)), float(np.sin(lam))
        cp, sp = float(np.cos(phi)), float(np.sin(phi))
        # Forward (toward camera from Earth center)
        fwd = np.array([cp * cl, cp * sl, sp], dtype=np.float64)
        # East (right on screen)
        right = np.array([-sl, cl, 0.0], dtype=np.float64)
        # North tangent (up on screen)
        up = np.array([-sp * cl, -sp * sl, cp], dtype=np.float64)
        return right, up, fwd

    def render_globe(self):
        """Warp the equirectangular Earth image onto the 3D sphere and project 3D orbits."""
        right, up, fwd = self._camera_basis()
        r_f = right.astype(np.float32)
        u_f = up.astype(np.float32)
        f_f = fwd.astype(np.float32)

        # ECEF unit vector for every visible sphere pixel
        wx = self._x_s * r_f[0] + self._y_s * u_f[0] + self._z_s * f_f[0]
        wy = self._x_s * r_f[1] + self._y_s * u_f[1] + self._z_s * f_f[1]
        wz = self._x_s * r_f[2] + self._y_s * u_f[2] + self._z_s * f_f[2]

        lat = np.arcsin(np.clip(wz, -1.0, 1.0))  # [-pi/2, pi/2]
        lon = np.arctan2(wy, wx)                  # [-pi, pi]

        self._img_buf.fill(0)
        if self._tex is not None:
            th, tw, _ = self._tex.shape
            u_idx = ((lon + np.pi) / (2.0 * np.pi) * (tw - 1)).astype(np.int32)
            v_idx = ((0.5 * np.pi - lat) / np.pi * (th - 1)).astype(np.int32)
            rgb = self._tex[v_idx, u_idx].astype(np.float32) * self._shade
            rgb_u8 = np.clip(rgb, 0, 255).astype(np.uint8)
        else:
            # Fallback blue shaded sphere if texture file missing
            base = np.array([35.0, 105.0, 175.0], dtype=np.float32) * self._shade
            rgb_u8 = np.clip(base, 0, 255).astype(np.uint8)

        self._img_buf[self._mask, :3] = rgb_u8
        self._img_buf[self._mask, 3] = 255
        # Transpose (H, W, 4) -> (W, H, 4) for PyQtGraph default column-major ImageItem
        self.globe_item.setImage(self._img_buf.transpose(1, 0, 2), autoLevels=False)

        self._render_3d_tracks(right, up, fwd)
        self._update_view_range()

    def _render_3d_tracks(self, right: np.ndarray, up: np.ndarray, fwd: np.ndarray):
        for item in self._overlay_items:
            self.plot_item.removeItem(item)
        self._overlay_items.clear()

        for tr in self._tracks:
            ecef = tr.get("ecef")
            if ecef is None or len(ecef) == 0:
                continue
            pts = np.asarray(ecef, dtype=np.float64) / Re  # normalized by Earth radius
            sx = pts @ right
            sy = pts @ up
            sz = pts @ fwd

            # Occluded if behind Earth plane (sz < 0) AND inside Earth silhouette (sx^2 + sy^2 < 1)
            occluded = (sz < 0.0) & ((sx * sx + sy * sy) < 0.995)

            front_x = np.where(~occluded, sx, np.nan)
            front_y = np.where(~occluded, sy, np.nan)
            color = tr.get("color", "#FFA500")
            width = float(tr.get("width", 2.4))

            front_curve = pg.PlotCurveItem(
                front_x, front_y, pen=pg.mkPen(color, width=width), connect="finite"
            )
            front_curve.setZValue(20)
            self.plot_item.addItem(front_curve)
            self._overlay_items.append(front_curve)

            # Satellite marker (only drawn when not behind Earth)
            m_idx = tr.get("marker_idx", -1)
            if m_idx is not None and len(pts) > 0:
                mi = m_idx if m_idx >= 0 else (len(pts) - 1)
                mi = max(0, min(mi, len(pts) - 1))
                if not occluded[mi]:
                    marker = pg.ScatterPlotItem(
                        [float(sx[mi])],
                        [float(sy[mi])],
                        size=int(tr.get("marker_size", 13)),
                        brush=pg.mkBrush(tr.get("marker_color", "#A2E4B8")),
                        pen=pg.mkPen("#FFFFFF", width=1.8),
                    )
                    marker.setZValue(30)
                    self.plot_item.addItem(marker)
                    self._overlay_items.append(marker)
