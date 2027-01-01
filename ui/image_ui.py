"""Astronomical Image Processing tab (Extinction, Parallax, Supernova) — pure PyQt6 + PyQtGraph + NumPy."""

from __future__ import annotations

import configparser
import math
import os
import numpy as np
from PyQt6 import QtCore, QtGui, QtWidgets
import pyqtgraph as pg

from methods.fits_io import asinh_stretch_qimage, circular_aperture_psf_photometry, read_fits, srgb_to_linear
from methods.globe import qimage_to_rgba
from methods.plot import DARK_PALETTE, LIGHT_PALETTE, GraphContainer, _style_plot_item, mount_graph_in_frame


def _qimage_to_linear_rgb(qimg: QtGui.QImage) -> np.ndarray:
    """Decode sRGB QImage [0..255] into physically linear RGB [0..1]."""
    rgba = qimage_to_rgba(qimg)
    return srgb_to_linear(rgba[:, :, :3])


def _linear_rgb_to_luma(lin_rgb: np.ndarray) -> np.ndarray:
    """Compute Rec.709 linear photometric luminance from linear RGB [0..1] or 2D array."""
    if lin_rgb.ndim == 2:
        return lin_rgb
    return 0.2126 * lin_rgb[:, :, 0] + 0.7152 * lin_rgb[:, :, 1] + 0.0722 * lin_rgb[:, :, 2]


def _qimage_to_luma(qimg: QtGui.QImage) -> np.ndarray:
    """Convert a QImage to a 2D float64 luminance array [0..255] for histograms."""
    rgba = qimage_to_rgba(qimg).astype(np.float64)
    return 0.2126 * rgba[:, :, 0] + 0.7152 * rgba[:, :, 1] + 0.0722 * rgba[:, :, 2]


class RegionGraphicsView(QtWidgets.QGraphicsView):
    """Interactive zoom/pan image viewer with scene-accurate crop selection."""

    region_cropped = QtCore.pyqtSignal(QtCore.QRect)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragMode(QtWidgets.QGraphicsView.DragMode.RubberBandDrag)
        self.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
        self.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)

        self._scene = QtWidgets.QGraphicsScene(self)
        self.setScene(self._scene)
        self._original_pixmap: QtGui.QPixmap | None = None
        self._current_pixmap: QtGui.QPixmap | None = None
        self._orig_linear: np.ndarray | None = None
        self._curr_linear: np.ndarray | None = None
        self._is_fits: bool = False
        self._is_panning = False
        self._drag_start_scene: QtCore.QPointF | None = None
        self._pan_last_pos: QtCore.QPointF | None = None

    def load_image(self, filepath: str) -> bool:
        ext = os.path.splitext(filepath)[1].lower()
        if ext in (".fits", ".fit", ".fts"):
            lin_data, _hdr = read_fits(filepath)
            qimg = asinh_stretch_qimage(lin_data)
            pix = QtGui.QPixmap.fromImage(qimg)
            if pix.isNull():
                return False
            self._orig_linear = lin_data
            self._curr_linear = lin_data
            self._is_fits = True
            self._original_pixmap = pix
            self._set_display_pixmap(pix)
            return True

        pix = QtGui.QPixmap(filepath)
        if pix.isNull():
            return False
        lin_rgb = _qimage_to_linear_rgb(pix.toImage())
        self._orig_linear = lin_rgb
        self._curr_linear = lin_rgb
        self._is_fits = False
        self._original_pixmap = pix
        self._set_display_pixmap(pix)
        return True

    def reset_crop(self):
        if self._original_pixmap is not None:
            self._curr_linear = self._orig_linear
            self._set_display_pixmap(self._original_pixmap)

    def clear_image(self):
        self._original_pixmap = None
        self._current_pixmap = None
        self._orig_linear = None
        self._curr_linear = None
        self._is_fits = False
        self._scene.clear()

    def current_qimage(self) -> QtGui.QImage | None:
        if self._current_pixmap is None or self._current_pixmap.isNull():
            return None
        return self._current_pixmap.toImage()

    def current_linear_data(self) -> tuple[np.ndarray | None, bool]:
        """Return (linear_flux_array, is_fits_adu)."""
        return self._curr_linear, self._is_fits

    def _set_display_pixmap(self, pix: QtGui.QPixmap):
        self._current_pixmap = pix
        self._scene.clear()
        self._scene.addPixmap(pix)
        self._scene.setSceneRect(QtCore.QRectF(pix.rect()))
        self.fitInView(self._scene.sceneRect(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self._is_panning = True
            self._pan_last_pos = event.position()
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == QtCore.Qt.MouseButton.LeftButton and self._current_pixmap is not None:
            self._drag_start_scene = self.mapToScene(event.position().toPoint())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_panning and self._pan_last_pos is not None:
            pos = event.position()
            delta = pos - self._pan_last_pos
            self._pan_last_pos = pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self._is_panning = False
            self.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
            event.accept()
            return

        if (
            event.button() == QtCore.Qt.MouseButton.LeftButton
            and self._drag_start_scene is not None
            and self._current_pixmap is not None
        ):
            end_scene = self.mapToScene(event.position().toPoint())
            rect_f = QtCore.QRectF(self._drag_start_scene, end_scene).normalized()
            rect = rect_f.toRect().intersected(self._current_pixmap.rect())
            self._drag_start_scene = None
            if rect.width() >= 6 and rect.height() >= 6:
                if self._curr_linear is not None:
                    h_l, w_l = self._curr_linear.shape[:2]
                    x0 = max(0, min(w_l - 1, rect.left()))
                    y0 = max(0, min(h_l - 1, rect.top()))
                    x1 = max(x0 + 1, min(w_l, rect.right() + 1))
                    y1 = max(y0 + 1, min(h_l, rect.bottom() + 1))
                    self._curr_linear = self._curr_linear[y0:y1, x0:x1].copy()
                cropped = self._current_pixmap.copy(rect)
                self._set_display_pixmap(cropped)
                self.region_cropped.emit(rect)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._current_pixmap is not None:
            self.fitInView(self._scene.sceneRect(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        if self._current_pixmap is None:
            return
        factor = 1.2 if event.angleDelta().y() > 0 else (1.0 / 1.2)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.scale(factor, factor)


class ImageProcess(QtWidgets.QWidget):
    """Astronomical Image Processing tab supporting Extinction, Parallax, and Supernova analysis."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_graph = None
        self._last_analysis: dict | None = None
        self._build_ui()

    def _is_dark(self) -> bool:
        cfg = configparser.ConfigParser()
        cfg.read("ui/conf.ini")
        return cfg["Config1"].get("darkmode", "True") == "True"

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # --- Principle & File Selection GroupBox ---
        top_group = QtWidgets.QGroupBox("Astronomical Image Analysis", self)
        top_layout = QtWidgets.QGridLayout(top_group)
        top_layout.setSpacing(6)

        top_layout.addWidget(QtWidgets.QLabel("Principle of Study :"), 0, 0)
        self.extinction = QtWidgets.QRadioButton("Extinction")
        self.extinction.setChecked(True)
        self.parallax = QtWidgets.QRadioButton("Parallax")
        self.supernova = QtWidgets.QRadioButton("Supernova")
        radio_row = QtWidgets.QHBoxLayout()
        radio_row.addWidget(self.extinction)
        radio_row.addWidget(self.parallax)
        radio_row.addWidget(self.supernova)
        radio_row.addStretch()

        radio_row.addWidget(QtWidgets.QLabel("Plate Scale (arcsec/px):"))
        self.plate_scale = QtWidgets.QDoubleSpinBox()
        self.plate_scale.setRange(0.001, 100.0)
        self.plate_scale.setDecimals(3)
        self.plate_scale.setValue(0.250)
        self.plate_scale.setFixedWidth(100)
        radio_row.addWidget(self.plate_scale)
        top_layout.addLayout(radio_row, 0, 1, 1, 3)

        self.label_1 = QtWidgets.QLabel("Image 1 [Reference / H_E] :")
        self.label_2 = QtWidgets.QLabel("Image 2 [Target / N_E] :")
        self.label_3 = QtWidgets.QLabel("Image 3 [Optional / L_E] :")
        self.image1_pass = QtWidgets.QLineEdit()
        self.image2_pass = QtWidgets.QLineEdit()
        self.image3_pass = QtWidgets.QLineEdit()
        self.image1_butt = QtWidgets.QToolButton()
        self.image2_butt = QtWidgets.QToolButton()
        self.image3_butt = QtWidgets.QToolButton()
        for btn in (self.image1_butt, self.image2_butt, self.image3_butt):
            btn.setText(" + ")

        for row_idx, (lbl, edit, btn) in enumerate(
            [
                (self.label_1, self.image1_pass, self.image1_butt),
                (self.label_2, self.image2_pass, self.image2_butt),
                (self.label_3, self.image3_pass, self.image3_butt),
            ],
            start=1,
        ):
            top_layout.addWidget(lbl, row_idx, 0)
            top_layout.addWidget(edit, row_idx, 1, 1, 2)
            top_layout.addWidget(btn, row_idx, 3)

        root.addWidget(top_group)

        # --- Dual Interactive Image Views (locked to equal 50/50 widths) ---
        views_splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        views_splitter.setChildrenCollapsible(False)

        left_box = QtWidgets.QWidget()
        left_box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        left_lay = QtWidgets.QVBoxLayout(left_box)
        left_lay.setContentsMargins(0, 0, 0, 0)
        self.view1_label = QtWidgets.QLabel("Region 1: Drag to select region INSIDE Nebula")
        self.view1_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.view1_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.graphicsview_1 = RegionGraphicsView()
        self.graphicsview_1.setMinimumSize(280, 220)
        self.graphicsview_1.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        left_lay.addWidget(self.view1_label)
        left_lay.addWidget(self.graphicsview_1, stretch=1)

        right_box = QtWidgets.QWidget()
        right_box.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        right_lay = QtWidgets.QVBoxLayout(right_box)
        right_lay.setContentsMargins(0, 0, 0, 0)
        self.view2_label = QtWidgets.QLabel("Region 2: Drag to select region OUTSIDE Nebula")
        self.view2_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.view2_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.graphicsview_2 = RegionGraphicsView()
        self.graphicsview_2.setMinimumSize(280, 220)
        self.graphicsview_2.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        right_lay.addWidget(self.view2_label)
        right_lay.addWidget(self.graphicsview_2, stretch=1)

        views_splitter.addWidget(left_box)
        views_splitter.addWidget(right_box)
        views_splitter.setStretchFactor(0, 1)
        views_splitter.setStretchFactor(1, 1)
        views_splitter.setSizes([10000, 10000])
        root.addWidget(views_splitter, stretch=3)

        # --- Bottom Analysis Row: Controls + Text Output + PyQtGraph Frame ---
        bottom_splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)

        ctrl_panel = QtWidgets.QWidget()
        ctrl_grid = QtWidgets.QGridLayout(ctrl_panel)
        ctrl_grid.setContentsMargins(0, 0, 0, 0)

        btn_col = QtWidgets.QVBoxLayout()
        self.image_result = QtWidgets.QPushButton("Analyze")
        self.image_plot = QtWidgets.QPushButton("Plot")
        self.reset_crop_btn = QtWidgets.QPushButton("Reset Crop")
        self.retry_btn = QtWidgets.QPushButton("Clear All")
        for b in (self.image_result, self.image_plot, self.reset_crop_btn, self.retry_btn):
            btn_col.addWidget(b)
        btn_col.addStretch()
        ctrl_grid.addLayout(btn_col, 0, 0, 2, 1)

        self.out_text = QtWidgets.QTextEdit()
        self.out_text.setReadOnly(True)
        self.out_text.setPlaceholderText("Load image(s), drag to crop regions if desired, then click Analyze.")
        ctrl_grid.addWidget(self.out_text, 0, 1)

        self.progressBar = QtWidgets.QProgressBar()
        self.progressBar.setRange(0, 100)
        self.progressBar.setValue(0)
        ctrl_grid.addWidget(self.progressBar, 1, 1)

        self.image_visio_frame = QtWidgets.QFrame()
        self.image_visio_frame.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.image_visio_frame.setFrameShadow(QtWidgets.QFrame.Shadow.Raised)
        self.image_webengine_layout = QtWidgets.QVBoxLayout(self.image_visio_frame)
        self.image_webengine_layout.setContentsMargins(2, 2, 2, 2)
        placeholder = QtWidgets.QLabel("Click 'Plot' to inspect flux histograms and profiles.")
        placeholder.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.image_webengine_layout.addWidget(placeholder)

        bottom_splitter.addWidget(ctrl_panel)
        bottom_splitter.addWidget(self.image_visio_frame)
        bottom_splitter.setStretchFactor(0, 2)
        bottom_splitter.setStretchFactor(1, 3)
        root.addWidget(bottom_splitter, stretch=2)

        # Connections
        self.image1_butt.clicked.connect(lambda: self._open_file(self.image1_pass, 1))
        self.image2_butt.clicked.connect(lambda: self._open_file(self.image2_pass, 2))
        self.image3_butt.clicked.connect(lambda: self._open_file(self.image3_pass, 3))
        self.extinction.toggled.connect(self._update_mode_labels)
        self.parallax.toggled.connect(self._update_mode_labels)
        self.supernova.toggled.connect(self._update_mode_labels)
        self.image_result.clicked.connect(self._analyze)
        self.image_plot.clicked.connect(self._plot_analysis)
        self.reset_crop_btn.clicked.connect(self._reset_crops)
        self.retry_btn.clicked.connect(self._clear_all)

        self.set_theme(self._is_dark())
        self._update_mode_labels()

    def set_theme(self, dark: bool):
        banner_style = (
            "QLabel { background-color: #1A2230; color: #FBB03B; padding: 5px; border-radius: 5px; font-weight: 600; }"
            if dark
            else "QLabel { background-color: #E2E8F0; color: #1E293B; padding: 5px; border-radius: 5px; font-weight: 600; }"
        )
        self.view1_label.setStyleSheet(banner_style)
        self.view2_label.setStyleSheet(banner_style)

    def _update_mode_labels(self):
        if self.extinction.isChecked():
            self.view1_label.setText("Region 1: Drag to select region INSIDE Nebula")
            self.view2_label.setText("Region 2: Drag to select region OUTSIDE Nebula (Sky Reference)")
            self.plate_scale.setEnabled(False)
        elif self.parallax.isChecked():
            self.view1_label.setText("Epoch 1 Image: Drag around target star")
            self.view2_label.setText("Epoch 2 Image: Drag around target star")
            self.plate_scale.setEnabled(True)
        else:
            self.view1_label.setText("Pre-Event Image (Baseline)")
            self.view2_label.setText("Event Image (Supernova / Transient)")
            self.plate_scale.setEnabled(False)

    def _open_file(self, target_edit: QtWidgets.QLineEdit, slot: int):
        file_name, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Open Astronomical Image",
            "",
            "Astronomical & Images (*.fits *.fit *.fts *.png *.jpg *.jpeg *.bmp *.tif *.tiff);;FITS Files (*.fits *.fit *.fts);;All Files (*)",
        )
        if not file_name:
            return
        target_edit.setText(file_name)
        if self.extinction.isChecked():
            # In Extinction mode, a single image can be loaded into both views for inside/outside cropping
            if slot == 2 or (slot == 1 and not self.image2_pass.text().strip()):
                self.graphicsview_1.load_image(file_name)
                self.graphicsview_2.load_image(file_name)
            elif slot == 1:
                self.graphicsview_1.load_image(file_name)
        else:
            if slot == 1:
                self.graphicsview_1.load_image(file_name)
            elif slot == 2:
                self.graphicsview_2.load_image(file_name)

    def _reset_crops(self):
        self.graphicsview_1.reset_crop()
        self.graphicsview_2.reset_crop()

    def _clear_all(self):
        for edit in (self.image1_pass, self.image2_pass, self.image3_pass):
            edit.clear()
        self.graphicsview_1.clear_image()
        self.graphicsview_2.clear_image()
        self.out_text.clear()
        self.progressBar.setValue(0)
        self._last_analysis = None

    def _analyze(self):
        try:
            self.progressBar.setValue(15)
            img1 = self.graphicsview_1.current_qimage()
            img2 = self.graphicsview_2.current_qimage()
            lin1, fits1 = self.graphicsview_1.current_linear_data()
            lin2, fits2 = self.graphicsview_2.current_linear_data()
            if img1 is None or img2 is None or lin1 is None or lin2 is None:
                raise ValueError("Please load image(s) into both view panels first.")

            luma1_disp = _qimage_to_luma(img1)
            luma2_disp = _qimage_to_luma(img2)
            flux1_2d = _linear_rgb_to_luma(lin1)
            flux2_2d = _linear_rgb_to_luma(lin2)
            unit_tag = "FITS Linear ADU" if (fits1 or fits2) else "Linearized sRGB Flux"
            self.progressBar.setValue(55)

            if self.extinction.isChecked():
                mean_in, med_in, std_in = float(np.mean(flux1_2d)), float(np.median(flux1_2d)), float(np.std(flux1_2d))
                mean_out, med_out, std_out = float(np.mean(flux2_2d)), float(np.median(flux2_2d)), float(np.std(flux2_2d))
                ratio = max(1e-9, mean_in / max(mean_out, 1e-9))
                tau = -math.log(min(ratio, 1e9))
                ext_mag = -2.5 * math.log10(ratio)
                snr = mean_in / max(std_out, 1e-9)

                rgb_block = ""
                if lin1.ndim == 3 and lin2.ndim == 3 and lin1.shape[2] >= 3 and lin2.shape[2] >= 3:
                    a_rgb = []
                    for ch in range(3):
                        r_ch = max(1e-9, float(np.mean(lin1[:, :, ch])) / max(float(np.mean(lin2[:, :, ch])), 1e-9))
                        a_rgb.append(-2.5 * math.log10(r_ch))
                    ebv = a_rgb[2] - a_rgb[1]  # B - G(V-proxy) color excess
                    rgb_block = (
                        f"\nMulti-Band Dust Reddening ({unit_tag}):\n"
                        f"  A_R = {a_rgb[0]:+.4f} mag | A_G = {a_rgb[1]:+.4f} mag | A_B = {a_rgb[2]:+.4f} mag\n"
                        f"  Color Excess E(B-V proxy): {ebv:+.4f} mag"
                    )

                summary = (
                    f"=== Interstellar Extinction ({unit_tag}) ===\n"
                    f"Inside Nebula (Region 1):  Mean={mean_in:.4g}, Median={med_in:.4g}, Std={std_in:.4g}\n"
                    f"Outside Nebula (Region 2): Mean={mean_out:.4g}, Median={med_out:.4g}, Std={std_out:.4g}\n"
                    f"Transmission Ratio (I_in / I_out): {ratio:.4f}\n"
                    f"Optical Depth (tau):               {tau:.4f}\n"
                    f"Extinction (A_lambda):             {ext_mag:+.4f} mag\n"
                    f"Estimated SNR:                     {snr:.2f}"
                    f"{rgb_block}"
                )
                self._last_analysis = {
                    "mode": "Extinction",
                    "luma1": luma1_disp,
                    "luma2": luma2_disp,
                    "label1": "Inside Nebula",
                    "label2": "Outside Nebula",
                }
            elif self.parallax.isChecked():
                psf1 = circular_aperture_psf_photometry(flux1_2d)
                psf2 = circular_aperture_psf_photometry(flux2_2d)
                dx, dy = psf2["xc"] - psf1["xc"], psf2["yc"] - psf1["yc"]
                shift_px = math.hypot(dx, dy)
                pscale = self.plate_scale.value()
                p_arcsec = (shift_px * pscale) / 2.0
                dist_pc = (1.0 / p_arcsec) if p_arcsec > 1e-6 else float("inf")
                dist_ly = dist_pc * 3.26156 if math.isfinite(dist_pc) else float("inf")
                fwhm_avg = 0.5 * (psf1["fwhm_px"] + psf2["fwhm_px"])
                summary = (
                    f"=== Stellar Parallax (2D Gaussian PSF • {unit_tag}) ===\n"
                    f"Epoch 1 Sub-Pixel Centroid: ({psf1['xc']:.3f}, {psf1['yc']:.3f}) px | FWHM={psf1['fwhm_px']:.2f} px\n"
                    f"Epoch 2 Sub-Pixel Centroid: ({psf2['xc']:.3f}, {psf2['yc']:.3f}) px | FWHM={psf2['fwhm_px']:.2f} px\n"
                    f"Seeing FWHM: {fwhm_avg:.2f} px ({fwhm_avg * pscale:.3f} arcsec)\n"
                    f"Angular Shift: dx={dx:+.3f} px, dy={dy:+.3f} px (|dr|={shift_px:.4f} px)\n"
                    f"Parallax Angle (p): {p_arcsec:.5f} arcsec (Scale: {pscale:.3f}\"/px)\n"
                    f"Estimated Distance: {dist_pc:.2f} pc ({dist_ly:.2f} light-years)"
                )
                self._last_analysis = {
                    "mode": "Parallax",
                    "luma1": luma1_disp,
                    "luma2": luma2_disp,
                    "label1": "Epoch 1",
                    "label2": "Epoch 2",
                }
            else:
                ap1 = circular_aperture_psf_photometry(flux1_2d)
                ap2 = circular_aperture_psf_photometry(flux2_2d)
                f1 = max(1e-9, ap1["flux"])
                f2 = max(1e-9, ap2["flux"])
                ratio = f2 / f1
                delta_mag = -2.5 * math.log10(ratio)
                summary = (
                    f"=== Supernova Aperture + Annular Sky Photometry ({unit_tag}) ===\n"
                    f"Pre-Event Net Flux: {ap1['flux']:.4g} | Sky={ap1['sky_med']:.4g}±{ap1['sky_std']:.3g} | SNR={ap1['snr']:.1f}\n"
                    f"Event Net Flux:     {ap2['flux']:.4g} | Sky={ap2['sky_med']:.4g}±{ap2['sky_std']:.3g} | SNR={ap2['snr']:.1f}\n"
                    f"Source Centroid:    ({ap2['xc']:.2f}, {ap2['yc']:.2f}) px | FWHM={ap2['fwhm_px']:.2f} px (r_ap={ap2['r_ap']:.1f} px)\n"
                    f"Flux Ratio (F_event / F_base): {ratio:.4f}\n"
                    f"Brightness Change (Delta m):   {delta_mag:+.4f} mag"
                )
                self._last_analysis = {
                    "mode": "Supernova",
                    "luma1": luma1_disp,
                    "luma2": luma2_disp,
                    "label1": "Pre-Event",
                    "label2": "Event Frame",
                }

            self.out_text.setText(summary)
            self.progressBar.setValue(100)
        except Exception as exc:
            self.progressBar.setValue(0)
            QtWidgets.QMessageBox.critical(self, "Image Analysis Error", f"{type(exc).__name__}: {exc}")

    def _plot_analysis(self):
        if self._last_analysis is None:
            self._analyze()
        if self._last_analysis is None:
            return

        dark = self._is_dark()
        palette = DARK_PALETTE if dark else LIGHT_PALETTE
        info = self._last_analysis

        h1, edges = np.histogram(info["luma1"].ravel(), bins=64, range=(0, 255))
        h2, _ = np.histogram(info["luma2"].ravel(), bins=64, range=(0, 255))
        centers = 0.5 * (edges[:-1] + edges[1:])

        container = GraphContainer(
            title=f"{info['mode']} Intensity Histogram", dark=dark, default_name=f"image_{info['mode'].lower()}"
        )
        pw = pg.PlotWidget()
        pw.setBackground(palette["background"])
        pi = pw.getPlotItem()
        _style_plot_item(pi, "", "Luminance (0–255)", "Pixel Count", dark)
        legend = pi.addLegend(offset=(10, 10))
        if dark:
            legend.setLabelTextColor("#E6EDF3")

        pi.plot(centers, h1, pen=pg.mkPen("#FFA500", width=2.2), name=info["label1"])
        pi.plot(centers, h2, pen=pg.mkPen("#40E0D0", width=2.2), name=info["label2"])
        container.set_content(pw, pi)
        self.current_graph = mount_graph_in_frame(self.image_visio_frame, container)
