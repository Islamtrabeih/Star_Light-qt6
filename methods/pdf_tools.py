"""Pure-PyQt6 PDF Report Generator (QPdfWriter) and Embedded PDF Viewer (zero fpdf/webengine)."""

from __future__ import annotations

import html
import os
import shutil
import time
from PyQt6 import QtCore, QtGui, QtPrintSupport, QtWidgets

try:
    from PyQt6 import QtPdf, QtPdfWidgets

    _HAS_QTPDF = True
except ImportError:
    _HAS_QTPDF = False


def _build_report_html(
    report_title: str,
    section_a: str,
    info_text: str,
    section_b: str,
    graph_png_path: str | None,
) -> str:
    today = time.strftime("%Y-%m-%d")
    logo_path = os.path.abspath("paints/star_Layer.png")
    logo_html = (
        f'<div style="text-align:center; margin-bottom:8px;">'
        f'<img src="file://{logo_path}" width="260" /></div>'
        if os.path.exists(logo_path)
        else ""
    )
    graph_html = ""
    if graph_png_path and os.path.exists(graph_png_path):
        abs_graph = os.path.abspath(graph_png_path)
        graph_html = (
            f'<div style="text-align:center; margin-top:12px;">'
            f'<img src="file://{abs_graph}" width="540" /></div>'
        )

    info_escaped = html.escape(str(info_text or "")).replace("\n", "<br/>")
    return f"""
    <html>
      <body style="font-family: 'Noto Sans', Arial, sans-serif; color: #1E293B; margin: 20px;">
        {logo_html}
        <h1 style="text-align:center; color:#E11D48; margin:4px 0;">{html.escape(report_title)}</h1>
        <p style="text-align:right; color:#64748B; font-style:italic; margin:0 0 12px 0;">
          Generated: {today}
        </p>
        <hr style="border: 1px solid #CBD5E1;" />
        <h3 style="color:#0F172A; margin-top:14px;">{html.escape(section_a)}</h3>
        <div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px;
                    padding:12px; font-family: monospace; font-size: 10pt; line-height: 1.45;">
          {info_escaped}
        </div>
        <h3 style="color:#0F172A; margin-top:18px;">{html.escape(section_b)}</h3>
        {graph_html}
        <p style="text-align:center; color:#94A3B8; font-size:9pt; margin-top:24px;">
          Star-Light Astronomical Analysis Suite
        </p>
      </body>
    </html>
    """


def generate_report_pdf(
    output_path: str,
    report_title: str,
    section_a: str,
    info_text: str,
    section_b: str,
    graph_png_path: str | None = None,
) -> tuple[str, str]:
    """Generate a PDF file using pure PyQt6 QPdfWriter and return (pdf_path, html_source)."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    abs_pdf = os.path.abspath(output_path)
    doc_html = _build_report_html(report_title, section_a, info_text, section_b, graph_png_path)

    doc = QtGui.QTextDocument()
    doc.setHtml(doc_html)

    writer = QtGui.QPdfWriter(abs_pdf)
    writer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
    writer.setResolution(150)
    writer.setPageMargins(QtCore.QMarginsF(14, 14, 14, 14), QtGui.QPageLayout.Unit.Millimeter)

    doc.print(writer)
    return abs_pdf, doc_html


class EmbeddedPdfViewer(QtWidgets.QWidget):
    """Embedded PyQt6 PDF Preview widget rendered directly inside the tab's graph layout."""

    back_requested = QtCore.pyqtSignal()

    def __init__(
        self,
        pdf_path: str,
        html_source: str | None = None,
        dark: bool = True,
        parent: QtWidgets.QWidget | None = None,
    ):
        super().__init__(parent)
        self.pdf_path = os.path.abspath(pdf_path)
        self.html_source = html_source
        self.dark = dark
        self._zoom = 1.0
        self._doc = QtGui.QTextDocument()
        if html_source:
            self._doc.setHtml(html_source)

        self._build_ui()

    @staticmethod
    def _smart_btn(label: str, tooltip: str) -> QtWidgets.QPushButton:
        btn = QtWidgets.QPushButton(label)
        btn.setProperty("graphBtn", True)
        btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tooltip)
        return btn

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(4)

        # Compact transparent smart toolbar matching GraphContainer
        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 2)
        bar.setSpacing(5)

        self.back_btn = self._smart_btn("← Graph", "Return to interactive PyQtGraph chart")
        self.back_btn.clicked.connect(self.back_requested.emit)
        bar.addWidget(self.back_btn)

        title = QtWidgets.QLabel(f"PDF: {os.path.basename(self.pdf_path)}")
        title.setStyleSheet(
            "font-weight: 600; color: #FFA500; font-size: 11px;"
            if self.dark
            else "font-weight: 600; color: #1F2937; font-size: 11px;"
        )
        bar.addWidget(title)
        bar.addStretch()

        self.zoom_out_btn = self._smart_btn("−", "Zoom Out")
        self.zoom_out_btn.clicked.connect(self._zoom_out)
        bar.addWidget(self.zoom_out_btn)

        self.zoom_fit_btn = self._smart_btn("⤢ Fit", "Fit Page Width")
        self.zoom_fit_btn.clicked.connect(self._zoom_fit)
        bar.addWidget(self.zoom_fit_btn)

        self.zoom_in_btn = self._smart_btn("+", "Zoom In")
        self.zoom_in_btn.clicked.connect(self._zoom_in)
        bar.addWidget(self.zoom_in_btn)

        self.print_btn = self._smart_btn("⎙ Print", "Print Report")
        self.print_btn.clicked.connect(self._print_dialog)
        bar.addWidget(self.print_btn)

        self.save_btn = self._smart_btn("⤓ PDF", "Save PDF Copy As...")
        self.save_btn.clicked.connect(self._save_as)
        bar.addWidget(self.save_btn)

        root.addLayout(bar)

        # Viewer body
        if _HAS_QTPDF and os.path.exists(self.pdf_path):
            self._pdf_doc = QtPdf.QPdfDocument(self)
            self._pdf_doc.load(self.pdf_path)
            self._viewer = QtPdfWidgets.QPdfView(self)
            self._viewer.setDocument(self._pdf_doc)
            self._viewer.setPageMode(QtPdfWidgets.QPdfView.PageMode.MultiPage)
            self._viewer.setZoomMode(QtPdfWidgets.QPdfView.ZoomMode.FitToWidth)
            root.addWidget(self._viewer, stretch=1)
        else:
            # Built-in PyQt6 QtPrintSupport page-accurate PDF print preview
            self._printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.PrinterMode.HighResolution)
            self._printer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
            self._preview = QtPrintSupport.QPrintPreviewWidget(self._printer, self)
            self._preview.paintRequested.connect(self._paint_preview)
            self._preview.setZoomMode(QtPrintSupport.QPrintPreviewWidget.ZoomMode.FitToWidth)
            root.addWidget(self._preview, stretch=1)

    def _paint_preview(self, printer: QtPrintSupport.QPrinter):
        self._doc.print(printer)

    def _zoom_in(self):
        if _HAS_QTPDF and hasattr(self, "_viewer"):
            self._zoom = min(3.0, self._zoom * 1.15)
            self._viewer.setZoomMode(QtPdfWidgets.QPdfView.ZoomMode.Custom)
            self._viewer.setZoomFactor(self._zoom)
        elif hasattr(self, "_preview"):
            self._preview.zoomIn(1.15)

    def _zoom_out(self):
        if _HAS_QTPDF and hasattr(self, "_viewer"):
            self._zoom = max(0.35, self._zoom / 1.15)
            self._viewer.setZoomMode(QtPdfWidgets.QPdfView.ZoomMode.Custom)
            self._viewer.setZoomFactor(self._zoom)
        elif hasattr(self, "_preview"):
            self._preview.zoomOut(1.15)

    def _zoom_fit(self):
        if _HAS_QTPDF and hasattr(self, "_viewer"):
            self._viewer.setZoomMode(QtPdfWidgets.QPdfView.ZoomMode.FitToWidth)
        elif hasattr(self, "_preview"):
            self._preview.fitToWidth()

    def _print_dialog(self):
        printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
        dlg = QtPrintSupport.QPrintDialog(printer, self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._doc.print(printer)

    def _save_as(self):
        target, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save PDF Report", os.path.basename(self.pdf_path), "PDF Files (*.pdf)"
        )
        if not target:
            return
        if not target.lower().endswith(".pdf"):
            target += ".pdf"
        shutil.copyfile(self.pdf_path, target)
        QtWidgets.QMessageBox.information(self, "PDF Saved", f"Report saved to:\n{target}")
