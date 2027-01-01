"""Pure-PyQt6 User Manual PDF generator and embedded Help -> User Manual viewer."""

from __future__ import annotations

import configparser
import os
import subprocess
import sys
from PyQt6 import QtCore, QtGui, QtPrintSupport, QtWidgets

from version import __version__

MANUAL_PDF_PATH = "paints/Manual.pdf"


def build_manual_html() -> str:
    logo_path = os.path.abspath("paints/star_Layer.png")
    logo_block = (
        f'<div style="text-align:center; margin-bottom:10px;">'
        f'<img src="file://{logo_path}" width="290" /></div>'
        if os.path.exists(logo_path)
        else ""
    )
    return f"""
    <html>
    <body style="font-family:'Noto Sans', Arial, sans-serif; color:#1E293B; line-height:1.5; margin:18px;">
      {logo_block}
      <h1 style="text-align:center; color:#D64B82; margin:4px 0;">Star-Light User Manual</h1>
      <p style="text-align:center; color:#64748B; margin-top:0;">
        Version {__version__} &bull; PyQt6 &bull; PyQtGraph &bull; NumPy
      </p>
      <hr style="border:1px solid #CBD5E1;" />

      <h2 style="color:#0F172A;">1. Overview &amp; Startup</h2>
      <p>
        <b>Star-Light</b> is a desktop suite for upper-atmosphere forecasting (NRLMSISE-00),
        solar activity prediction, orbital mechanics, real-time TLE satellite tracking, and
        astronomical image analysis. On startup, the theme-matched splash screen verifies
        all project directories and <b>SHA-256 checksums</b> (<code>checksums.json</code>), then
        opens the main window and displays the current month's celestial events from
        <b>seasky.org</b>.
      </p>

      <h2 style="color:#0F172A;">2. Atmosphere &amp; Solar Activity Tabs</h2>
      <ul>
        <li><b>Atmosphere:</b> Computes 1965–present atmospheric composition (Density, Temperature,
            Atomic/Molecular Oxygen &amp; Nitrogen, Helium, Hydrogen, Argon) at 100–1000 km using
            NRLMSISE-00, plus <b>Manual CSV</b> upload with seasonal decomposition and ACF/PACF.</li>
        <li><b>Solar Activity:</b> Forecasts Sunspot Number (SSN), F10.7 flux, Solar Irradiance (1 AU),
            and CME properties on monthly or daily timelines.</li>
        <li><b>Forecasting Methods (Edit &rarr; Preferences):</b>
            <code>T.S.E</code> (Holt-Winters), <code>ARIMA</code>, <code>SARIMA</code>, and
            <code>LSTM</code> (neural network with built-in vectorized NumPy fallback).</li>
        <li><b>Embedded PDF Reports:</b> Click <b>Paper</b> after plotting to preview, zoom, print,
            or save a PDF report right inside the graph panel.</li>
      </ul>

      <h2 style="color:#0F172A;">3. Orbit Tab (Groundtracks, Debris, Perturbations &amp; Maneuvers)</h2>
      <ul>
        <li><b>Groundtrack &amp; Debris (2D / 3D):</b> Renders satellite tracks and nearby orbital
            debris (&plusmn;5 km SMA) over the real Earth map (<code>paints/earth.jpg</code>) or
            wrapped onto an interactive 3D textured sphere (drag to rotate, scroll to zoom).</li>
        <li><b>Propagate:</b> Real-time <code>1x</code> animated groundtrack &amp; 3D globe playback.</li>
        <li><b>Lifetime / Perturbations:</b>
          <ul>
            <li><b>Drag:</b> Simplified Standard Atmosphere, Simplified Solar Activity (F10.7/Ap), or Detailed RK4 drag.</li>
            <li><b>Oblateness (Zonal Harmonics):</b> Select <code>J2 Only</code>, <code>J2 + J3</code>,
                <code>J2 + J3 + J4</code>, or <code>Full J2–J6</code> to compute analytical secular rates
                (d&Omega;/dt, d&omega;/dt, Sun-Synchronous &amp; Critical Inclination checks) and 4-panel RK4 evolution.</li>
            <li><b>Drag + Oblateness:</b> Simultaneous RK4 integration of atmospheric drag and Earth
                zonal harmonics to evaluate coupled decay and orbital plane drift.</li>
          </ul>
        </li>
        <li><b>Maneuver:</b> Computes <b>Hohmann Transfer</b>, <b>Bi-Elliptic Transfer</b>,
            <b>Plane Change</b> (pure or combined apogee burn), and <b>Phasing Rendezvous</b>
            with &Delta;v breakdown, transfer time, Tsiolkovsky propellant estimate, and 2D orbit diagrams.</li>
      </ul>

      <h2 style="color:#0F172A;">4. Live Satellite Tab (Real-Time TLE Tracking)</h2>
      <p>
        Propagates standard NORAD <b>Two-Line Elements (TLE)</b> at real <code>1x</code> orbital speed
        synced to UTC using J2 precession and IAU-1982 GMST rotation. Choose presets (ISS, Hubble,
        NOAA-19, Sentinel-2A, GPS, Molniya, GEO) or paste custom TLE lines, switch between 2D Earth Map
        (with solar terminator &amp; visibility footprint) and 3D Textured Globe, and monitor live
        Altitude and Orbital Velocity graphs.
      </p>

      <h2 style="color:#0F172A;">5. Image Processing Tab</h2>
      <p>
        Load astronomical images into equal-width zoomable/croppable views (Region 1 &amp; Region 2) to
        compute <b>Interstellar Extinction</b> (&tau;, A<sub>&lambda;</sub>, SNR),
        <b>Stellar Parallax</b> (centroid shift &amp; distance in pc/ly), or
        <b>Supernova Photometry</b> (&Delta;m) with comparative luminance histograms.
      </p>

      <h2 style="color:#0F172A;">6. Preferences, Notifications &amp; Integrity</h2>
      <ul>
        <li>Switch Dark / Light themes, forecasting method, timeline, and fonts in <b>Edit &rarr; Preferences</b>.</li>
        <li>Long computations run in background threads and display a completion notification popup.</li>
        <li>Verify project file checksums anytime via <b>Help &rarr; Verify Project Checksums</b> or
            <code>python3 -m methods.integrity --verify</code>.</li>
      </ul>

      <hr style="border:1px solid #CBD5E1;" />
      <p style="text-align:center; color:#64748B; font-size:9pt;">
        Star-Light v{__version__} &mdash; Islam Reda Ahmed &amp; Rahma Ashraf Khalil
      </p>
    </body>
    </html>
    """


def build_manual_pdf(output_path: str = MANUAL_PDF_PATH) -> str:
    """Generate paints/Manual.pdf using pure PyQt6 QPdfWriter."""
    abs_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    doc = QtGui.QTextDocument()
    doc.setHtml(build_manual_html())
    writer = QtGui.QPdfWriter(abs_path)
    writer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
    writer.setResolution(150)
    writer.setPageMargins(QtCore.QMarginsF(14, 14, 14, 14), QtGui.QPageLayout.Unit.Millimeter)
    doc.print(writer)
    return abs_path


class ManualDialog(QtWidgets.QDialog):
    """Embedded in-app Star-Light User Manual dialog (linked to Help -> User Manual)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Star-Light v{__version__} — User Manual")
        self.setWindowIcon(QtGui.QIcon("paints/star.png"))
        self.resize(860, 680)
        self._doc = QtGui.QTextDocument(self)
        self._doc.setHtml(build_manual_html())
        self._build_ui()

    @staticmethod
    def _smart_btn(text: str, tip: str) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(text)
        b.setProperty("graphBtn", True)
        b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        return b

    def _build_ui(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)

        bar = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(f"Star-Light v{__version__} User Manual")
        title.setStyleSheet("font-weight: 700; font-size: 13px;")
        bar.addWidget(title)
        bar.addStretch()

        btn_out = self._smart_btn("−", "Zoom Out")
        btn_fit = self._smart_btn("⤢ Fit", "Fit Page Width")
        btn_in = self._smart_btn("+", "Zoom In")
        btn_print = self._smart_btn("⎙ Print", "Print Manual")
        btn_ext = self._smart_btn("↗ Open PDF", "Open paints/Manual.pdf in external PDF viewer")
        btn_close = self._smart_btn("Close", "Close Manual")

        for b in (btn_out, btn_fit, btn_in, btn_print, btn_ext, btn_close):
            bar.addWidget(b)
        lay.addLayout(bar)

        self._printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.PrinterMode.HighResolution)
        self._printer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
        self._preview = QtPrintSupport.QPrintPreviewWidget(self._printer, self)
        self._preview.paintRequested.connect(self._doc.print)
        self._preview.setZoomMode(QtPrintSupport.QPrintPreviewWidget.ZoomMode.FitToWidth)
        lay.addWidget(self._preview, stretch=1)

        btn_out.clicked.connect(lambda: self._preview.zoomOut(1.15))
        btn_fit.clicked.connect(self._preview.fitToWidth)
        btn_in.clicked.connect(lambda: self._preview.zoomIn(1.15))
        btn_print.clicked.connect(self._print_manual)
        btn_ext.clicked.connect(self._open_external_pdf)
        btn_close.clicked.connect(self.accept)

    def _print_manual(self):
        printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.PrinterMode.HighResolution)
        dlg = QtPrintSupport.QPrintDialog(printer, self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._doc.print(printer)

    def _open_external_pdf(self):
        pdf_path = os.path.abspath(MANUAL_PDF_PATH)
        if not os.path.exists(pdf_path):
            build_manual_pdf(pdf_path)
        try:
            if sys.platform.startswith("win"):
                os.startfile(pdf_path)
            elif sys.platform.startswith("darwin"):
                subprocess.Popen(["open", pdf_path])
            else:
                subprocess.Popen(["xdg-open", pdf_path])
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Open PDF", f"Could not open {pdf_path}:\n{exc}")
