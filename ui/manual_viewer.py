"""Pure-PyQt6 Professional Illustrated User Manual Generator & In-App Viewer.

Features:
- Full-bleed deep-space black Cover Page with centered Star-Light logo & version underneath
- Pixel-accurate vector-arrow annotated screenshots generated via PyQt6 QPainter (zero Pillow)
- Multi-page editorial layout (TOC, Module Walkthroughs, Mathematical Reference, Crash Guide)
- Shared rendering pipeline for both `paints/Manual.pdf` and `Help -> User Manual` preview
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
from PyQt6 import QtCore, QtGui, QtPrintSupport, QtWidgets

from version import __version__

MANUAL_PDF_PATH = "paints/Manual.pdf"
ANNOTATED_DIR = "paints/manual"

# Virtual A4 canvas (exact 1 : sqrt(2) aspect ratio)
PAGE_W = 1240
PAGE_H = 1754


def _font(px: int, weight: QtGui.QFont.Weight = QtGui.QFont.Weight.Normal, letter_spacing: float = 0.0) -> QtGui.QFont:
    """Create a resolution-independent font sized in virtual canvas pixels."""
    f = QtGui.QFont("Noto Sans")
    f.setPixelSize(int(px))
    f.setWeight(weight)
    if letter_spacing:
        f.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, letter_spacing)
    return f


# ---------------------------------------------------------------------------
# 1. Pure-PyQt6 Arrow-Annotated Screenshot Generator
# ---------------------------------------------------------------------------
# Each annotation entry:
#   (num, short_label, (target_fx, target_fy), (badge_fx, badge_fy), color_hex)
#   target_fx/fy: normalized [0..1] coordinates inside the 1540x976 screenshot
#   badge_fx/fy : normalized [0..1] coordinates on the outer annotated canvas
_ANNOTATION_SPECS: dict[str, dict] = {
    "fig1_atmosphere.png": {
        "source": "paints/Screenshot_20270101_140912.png",
        "title": "Atmosphere Module — UI Anatomy",
        "callouts": [
            (1, "Module Tabs", (0.026, 0.16), (0.09, 0.045), "#FBB03B"),
            (2, "Data Source & CSV", (0.23, 0.14), (0.31, 0.045), "#ED6EA0"),
            (3, "Date, Height & Species", (0.66, 0.19), (0.61, 0.045), "#40E0D0"),
            (4, "Method & Hyperparams", (0.85, 0.435), (0.89, 0.045), "#FBB03B"),
            (5, "Result / Plot / Paper", (0.09, 0.60), (0.12, 0.955), "#ED6EA0"),
            (6, "Forecast & Crosshair", (0.40, 0.69), (0.38, 0.955), "#40E0D0"),
            (7, "Overview Range Slider", (0.58, 0.925), (0.64, 0.955), "#FBB03B"),
            (8, "Satellite Advice", (0.84, 0.56), (0.89, 0.955), "#ED6EA0"),
        ],
    },
    "fig2_orbit.png": {
        "source": "paints/Screenshot_20270101_140957.png",
        "title": "Orbit Module — 3D Globe & Controls",
        "callouts": [
            (1, "Analysis Mode", (0.38, 0.135), (0.15, 0.045), "#FBB03B"),
            (2, "Orbital Elements / R-V", (0.58, 0.175), (0.50, 0.045), "#40E0D0"),
            (3, "View Reset & PNG", (0.625, 0.315), (0.84, 0.045), "#ED6EA0"),
            (4, "Result / Plot / Paper", (0.09, 0.355), (0.14, 0.955), "#ED6EA0"),
            (5, "3D Shaded Earth Globe", (0.41, 0.63), (0.48, 0.955), "#40E0D0"),
            (6, "Satellite Recommendations", (0.82, 0.345), (0.84, 0.955), "#FBB03B"),
        ],
    },
    "fig3_live_satellite.png": {
        "source": "paints/Screenshot_20270101_141014.png",
        "title": "Live Satellite — Real-Time TLE Tracker",
        "callouts": [
            (1, "Preset & 2D/3D View", (0.21, 0.14), (0.12, 0.045), "#FBB03B"),
            (2, "Live UTC Telemetry", (0.38, 0.28), (0.38, 0.045), "#40E0D0"),
            (3, "Real-Time 1x & Sync", (0.64, 0.14), (0.64, 0.045), "#ED6EA0"),
            (4, "Custom TLE & PNG", (0.88, 0.185), (0.89, 0.045), "#FBB03B"),
            (5, "2D Map & Terminator", (0.25, 0.72), (0.17, 0.955), "#40E0D0"),
            (6, "Visibility Footprint", (0.50, 0.665), (0.50, 0.955), "#FBB03B"),
            (7, "Live Altitude & Speed", (0.80, 0.68), (0.84, 0.955), "#ED6EA0"),
        ],
    },
    "fig4_image_processing.png": {
        "source": "paints/Screenshot_20270101_141152.png",
        "title": "Image Processing — Dual Photometry",
        "callouts": [
            (1, "Study Principle", (0.42, 0.135), (0.12, 0.045), "#ED6EA0"),
            (2, "Multi-Frame Loader", (0.55, 0.215), (0.38, 0.045), "#40E0D0"),
            (3, "Equal-Width Regions", (0.72, 0.305), (0.64, 0.045), "#FBB03B"),
            (4, "Plate Scale (arcsec/px)", (0.93, 0.135), (0.89, 0.045), "#ED6EA0"),
            (5, "Analyze / Plot / Reset", (0.09, 0.78), (0.15, 0.955), "#FBB03B"),
            (6, "Photometric Metrics", (0.33, 0.82), (0.49, 0.955), "#40E0D0"),
            (7, "Intensity Histogram", (0.74, 0.83), (0.84, 0.955), "#ED6EA0"),
        ],
    },
}


def _draw_callout_arrow(
    painter: QtGui.QPainter,
    start: QtCore.QPointF,
    end: QtCore.QPointF,
    color: QtGui.QColor,
):
    """Draw a high-contrast sleek vector arrow with shadow halo, arrowhead, and target ring."""
    # Dark outer halo for instant readability over both bright clouds and dark space
    halo_pen = QtGui.QPen(QtGui.QColor(5, 8, 14, 210), 6.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap)
    painter.setPen(halo_pen)
    painter.drawLine(start, end)

    # Colored shaft
    shaft_pen = QtGui.QPen(color, 3.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap)
    painter.setPen(shaft_pen)
    painter.drawLine(start, end)

    # Arrowhead at end
    dx = end.x() - start.x()
    dy = end.y() - start.y()
    angle = math.atan2(dy, dx)
    head_len = 15.0
    head_spread = 0.44

    p1 = QtCore.QPointF(
        end.x() - head_len * math.cos(angle - head_spread),
        end.y() - head_len * math.sin(angle - head_spread),
    )
    p2 = QtCore.QPointF(
        end.x() - head_len * math.cos(angle + head_spread),
        end.y() - head_len * math.sin(angle + head_spread),
    )
    poly = QtGui.QPolygonF([end, p1, p2])
    painter.setBrush(color)
    painter.setPen(QtGui.QPen(QtGui.QColor(5, 8, 14, 220), 1.5))
    painter.drawPolygon(poly)

    # Glowing target ring right at tip
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(color, 2.2))
    painter.drawEllipse(end, 8.5, 8.5)
    painter.setBrush(QtGui.QColor("#FFFFFF"))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.drawEllipse(end, 3.2, 3.2)


def generate_annotated_screenshot(out_filename: str, spec: dict, force: bool = True) -> str:
    """Create a crisp arrow-annotated diagram PNG from a raw screenshot in paints/."""
    os.makedirs(ANNOTATED_DIR, exist_ok=True)
    out_path = os.path.abspath(os.path.join(ANNOTATED_DIR, out_filename))
    src_path = os.path.abspath(spec["source"])
    if not os.path.exists(src_path):
        return ""
    if not force and os.path.exists(out_path):
        return out_path

    src_img = QtGui.QImage(src_path)
    if src_img.isNull():
        return ""

    # Canvas with sleek dark top & bottom annotation strips so callout pills never cover UI controls
    cw, ch = 1660, 1180
    margin_x = 60
    margin_top = 102
    img_w = cw - 2 * margin_x
    img_h = ch - 2 * margin_top  # 976px exact native height!

    canvas = QtGui.QImage(cw, ch, QtGui.QImage.Format.Format_RGB32)
    canvas.fill(QtGui.QColor("#0B0F17"))

    p = QtGui.QPainter(canvas)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)

    # Subtle outer frame border
    p.setPen(QtGui.QPen(QtGui.QColor("#243044"), 2))
    p.setBrush(QtGui.QColor("#0B0F17"))
    p.drawRoundedRect(QtCore.QRectF(2, 2, cw - 4, ch - 4), 16, 16)

    # Screenshot drop frame + clipped image
    img_rect = QtCore.QRectF(margin_x, margin_top, img_w, img_h)
    p.setPen(QtGui.QPen(QtGui.QColor("#334155"), 2))
    p.drawRect(img_rect.adjusted(-1, -1, 1, 1))
    p.drawImage(img_rect, src_img)

    # Draw arrows & numbered pill callouts
    badge_font = _font(19, QtGui.QFont.Weight.Bold)
    num_font = _font(19, QtGui.QFont.Weight.ExtraBold)
    fm = QtGui.QFontMetrics(badge_font)

    for num, label, (tfx, tfy), (bfx, bfy), col_hex in spec["callouts"]:
        col = QtGui.QColor(col_hex)
        tx = img_rect.left() + tfx * img_rect.width()
        ty = img_rect.top() + tfy * img_rect.height()

        bx = bfx * cw
        by = bfy * ch

        # Compute pill box dimensions
        txt_w = fm.horizontalAdvance(label)
        pill_h = 38.0
        pill_w = txt_w + 54.0
        pill_x = max(14.0, min(cw - pill_w - 14.0, bx - pill_w / 2.0))
        pill_y = by - pill_h / 2.0
        pill_rect = QtCore.QRectF(pill_x, pill_y, pill_w, pill_h)

        # Anchor arrow from bottom of top pills or top of bottom pills
        is_top = bfy < 0.5
        anchor_x = max(pill_rect.left() + 20.0, min(pill_rect.right() - 20.0, tx if abs(tx - bx) < 160 else bx))
        anchor_y = pill_rect.bottom() if is_top else pill_rect.top()
        start_pt = QtCore.QPointF(anchor_x, anchor_y)
        end_pt = QtCore.QPointF(tx, ty)

        # Draw sleek arrow first (underneath badge border)
        _draw_callout_arrow(p, start_pt, end_pt, col)

        # Pill background
        p.setPen(QtGui.QPen(col, 2.2))
        p.setBrush(QtGui.QColor("#111827"))
        p.drawRoundedRect(pill_rect, 19.0, 19.0)

        # Number circle on left of pill
        circ_r = 13.0
        circ_cx = pill_rect.left() + 19.0
        circ_cy = pill_rect.center().y()
        p.setBrush(col)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.drawEllipse(QtCore.QPointF(circ_cx, circ_cy), circ_r, circ_r)

        p.setFont(num_font)
        p.setPen(QtGui.QColor("#07080A"))
        p.drawText(
            QtCore.QRectF(circ_cx - circ_r, circ_cy - circ_r, 2 * circ_r, 2 * circ_r),
            QtCore.Qt.AlignmentFlag.AlignCenter,
            str(num),
        )

        # Callout label text
        p.setFont(badge_font)
        p.setPen(QtGui.QColor("#F8FAFC"))
        p.drawText(
            QtCore.QRectF(pill_rect.left() + 38.0, pill_rect.top(), pill_rect.width() - 46.0, pill_rect.height()),
            QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft,
            label,
        )

    p.end()
    canvas.save(out_path, "PNG")
    return out_path


def ensure_annotated_screenshots(force: bool = False) -> dict[str, str]:
    """Ensure all 4 arrow-annotated screenshots exist in paints/manual/."""
    paths = {}
    for fname, spec in _ANNOTATION_SPECS.items():
        paths[fname] = generate_annotated_screenshot(fname, spec, force=force)
    return paths


# ---------------------------------------------------------------------------
# 2. Creative Editorial Multi-Page PDF Renderer (Full-Bleed Black Cover + Pages)
# ---------------------------------------------------------------------------
def _draw_cover_page(p: QtGui.QPainter):
    """Page 1: Full-bleed pure black background, centered Star-Light logo, version right underneath."""
    p.save()
    # Pure deep-space black canvas edge-to-edge
    p.fillRect(0, 0, PAGE_W, PAGE_H, QtGui.QColor("#040508"))

    cx, cy = PAGE_W / 2.0, PAGE_H * 0.45

    # Subtle deterministic starfield dots (drawn with opaque muted colors so QPdfWriter stays crisp)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    star_colors = [
        QtGui.QColor("#475569"),
        QtGui.QColor("#64748B"),
        QtGui.QColor("#94A3B8"),
        QtGui.QColor("#785A28"),
        QtGui.QColor("#7A3352"),
    ]
    for i in range(110):
        sx = ((i * 397 + 131) % (PAGE_W - 80)) + 40
        sy = ((i * 613 + 79) % (PAGE_H - 120)) + 60
        if abs(sx - cx) < 380 and abs(sy - cy) < 250:
            continue
        r = 1.0 + (i % 3) * 0.55
        p.setBrush(star_colors[i % len(star_colors)])
        p.drawEllipse(QtCore.QPointF(float(sx), float(sy)), r, r)

    # Ultra-subtle crisp orbital rings framing the centered logo
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    p.setPen(QtGui.QPen(QtGui.QColor("#1A2232"), 1.3))
    p.drawEllipse(QtCore.QPointF(cx, cy), 420.0, 420.0)
    p.setPen(QtGui.QPen(QtGui.QColor("#241926"), 1.2, QtCore.Qt.PenStyle.DashLine))
    p.drawEllipse(QtCore.QPointF(cx, cy), 515.0, 515.0)

    # Top thin rose-to-gold gradient accent bar
    top_grad = QtGui.QLinearGradient(0, 0, PAGE_W, 0)
    top_grad.setColorAt(0.0, QtGui.QColor("#040508"))
    top_grad.setColorAt(0.25, QtGui.QColor("#ED6EA0"))
    top_grad.setColorAt(0.75, QtGui.QColor("#FBB03B"))
    top_grad.setColorAt(1.0, QtGui.QColor("#040508"))
    p.fillRect(0, 0, PAGE_W, 8, top_grad)

    # Minimal tracked uppercase header near top
    p.setFont(_font(18, QtGui.QFont.Weight.DemiBold, letter_spacing=6.5))
    p.setPen(QtGui.QColor("#94A3B8"))
    p.drawText(
        QtCore.QRectF(0, 115, PAGE_W, 44),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        "OFFICIAL USER MANUAL",
    )

    # Centered Logo (paints/star_Layer.png) dead-middle of the black cover
    logo_path = os.path.abspath("paints/star_Layer.png")
    logo_bottom_y = cy + 125.0
    if os.path.exists(logo_path):
        logo = QtGui.QImage(logo_path)
        if not logo.isNull():
            # Pre-composite transparent logo onto pure #040508 RGB32 so QPdfWriter preserves exact glow
            comp = QtGui.QImage(logo.size(), QtGui.QImage.Format.Format_RGB32)
            comp.fill(QtGui.QColor("#040508"))
            cp = QtGui.QPainter(comp)
            cp.drawImage(0, 0, logo)
            cp.end()
            target_w = 700.0
            target_h = target_w * (comp.height() / max(1, comp.width()))
            logo_rect = QtCore.QRectF(cx - target_w / 2.0, cy - target_h / 2.0, target_w, target_h)
            p.drawImage(logo_rect, comp)
            logo_bottom_y = logo_rect.bottom()

    # Thin rose-gold divider right beneath the logo
    rule_y = logo_bottom_y + 34.0
    rule_grad = QtGui.QLinearGradient(cx - 210, rule_y, cx + 210, rule_y)
    rule_grad.setColorAt(0.0, QtGui.QColor("#ED6EA0"))
    rule_grad.setColorAt(1.0, QtGui.QColor("#FBB03B"))
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(rule_grad)
    p.drawRoundedRect(QtCore.QRectF(cx - 210, rule_y, 420, 4.0), 2, 2)

    # Version cleanly centered right underneath the logo (high contrast on pure black!)
    p.setFont(_font(38, QtGui.QFont.Weight.Bold, letter_spacing=3.5))
    p.setPen(QtGui.QColor("#FBB03B"))
    p.drawText(
        QtCore.QRectF(0, rule_y + 30.0, PAGE_W, 58),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        f"Version {__version__}",
    )

    # Subtitle beneath Version
    p.setFont(_font(21, QtGui.QFont.Weight.Normal))
    p.setPen(QtGui.QColor("#E2E8F0"))
    p.drawText(
        QtCore.QRectF(120, rule_y + 106.0, PAGE_W - 240, 84),
        QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.TextFlag.TextWordWrap,
        "Upper Atmosphere Modeling  •  Solar Space-Weather Forecasting\n"
        "Astrodynamics & Perturbations  •  Real-Time TLE Tracking  •  Astronomical Imaging",
    )

    # Sleek pill badge stack (opaque dark fill so QPdfWriter renders crisp border & cyan text)
    pill_y = rule_y + 208.0
    pill_rect = QtCore.QRectF(cx - 265, pill_y, 530, 46)
    p.setBrush(QtGui.QColor("#111722"))
    p.setPen(QtGui.QPen(QtGui.QColor("#2D3A4E"), 1.6))
    p.drawRoundedRect(pill_rect, 23, 23)
    p.setFont(_font(18, QtGui.QFont.Weight.DemiBold))
    p.setPen(QtGui.QColor("#40E0D0"))
    p.drawText(pill_rect, QtCore.Qt.AlignmentFlag.AlignCenter, "PyQt6   •   PyQtGraph   •   NumPy   •   MIT License")

    # Minimal bottom author & edition line
    p.setPen(QtGui.QPen(QtGui.QColor("#1E293B"), 1.2))
    p.drawLine(QtCore.QPointF(160, PAGE_H - 140), QtCore.QPointF(PAGE_W - 160, PAGE_H - 140))

    p.setFont(_font(18, QtGui.QFont.Weight.Normal))
    p.setPen(QtGui.QColor("#CBD5E1"))
    p.drawText(
        QtCore.QRectF(0, PAGE_H - 120, PAGE_W, 34),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        "Authors: Islam Reda Ahmed  &  Rahma Ashraf Khalil",
    )
    p.setFont(_font(15, QtGui.QFont.Weight.Normal))
    p.setPen(QtGui.QColor("#64748B"))
    p.drawText(
        QtCore.QRectF(0, PAGE_H - 84, PAGE_W, 30),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        "Complete Architecture, Visual Walkthrough & Crash Diagnostics Reference",
    )

    # Matching thin bottom gradient bar
    p.fillRect(0, PAGE_H - 8, PAGE_W, 8, top_grad)
    p.restore()


def _draw_interior_chrome(p: QtGui.QPainter, chapter_tag: str, page_num: int, total_pages: int):
    """Consistent, crisp editorial page header & footer for interior pages (Pages 2..N)."""
    p.fillRect(0, 0, PAGE_W, PAGE_H, QtGui.QColor("#FFFFFF"))

    # Top sleek dark ribbon
    p.fillRect(0, 0, PAGE_W, 56, QtGui.QColor("#0B0F17"))
    grad = QtGui.QLinearGradient(0, 56, PAGE_W, 56)
    grad.setColorAt(0.0, QtGui.QColor("#ED6EA0"))
    grad.setColorAt(1.0, QtGui.QColor("#FBB03B"))
    p.fillRect(0, 56, PAGE_W, 4, grad)

    # Small star icon + header text
    icon_p = os.path.abspath("paints/star.png")
    if os.path.exists(icon_p):
        p.drawImage(QtCore.QRectF(56, 13, 30, 30), QtGui.QImage(icon_p))

    p.setFont(_font(19, QtGui.QFont.Weight.Bold))
    p.setPen(QtGui.QColor("#F8FAFC"))
    p.drawText(QtCore.QRectF(96, 0, 360, 56), QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft, f"STAR-LIGHT  v{__version__}")

    p.setFont(_font(16, QtGui.QFont.Weight.DemiBold, letter_spacing=1.2))
    p.setPen(QtGui.QColor("#FBB03B"))
    p.drawText(QtCore.QRectF(500, 0, PAGE_W - 560, 56), QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignRight, chapter_tag.upper())

    # Bottom footer line + page numbering
    p.setPen(QtGui.QPen(QtGui.QColor("#CBD5E1"), 1.2))
    p.drawLine(QtCore.QPointF(60, PAGE_H - 68), QtCore.QPointF(PAGE_W - 60, PAGE_H - 68))

    p.setFont(_font(15, QtGui.QFont.Weight.Normal))
    p.setPen(QtGui.QColor("#64748B"))
    p.drawText(QtCore.QRectF(60, PAGE_H - 60, 660, 38), QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft, "Star-Light Official User Manual  •  PyQt6 / PyQtGraph / NumPy")
    p.setPen(QtGui.QColor("#0F172A"))
    p.setFont(_font(15, QtGui.QFont.Weight.Bold))
    p.drawText(QtCore.QRectF(PAGE_W - 260, PAGE_H - 60, 200, 38), QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignRight, f"Page {page_num} of {total_pages}")


def _draw_html_block(p: QtGui.QPainter, html: str, x: float, y: float, w: float, max_h: float):
    """Render styled rich-text HTML cleanly inside a given bounding box (pixel-exact across DPIs)."""
    doc = QtGui.QTextDocument()
    doc.setDefaultFont(_font(18))
    doc.setDocumentMargin(0)
    doc.setHtml(html)
    doc.setTextWidth(w)
    p.save()
    p.translate(x, y)
    clip = QtCore.QRectF(0, 0, w, max_h)
    doc.drawContents(p, clip)
    p.restore()
    return doc.size().height()


def _draw_section_banner(p: QtGui.QPainter, num_str: str, title: str, subtitle: str, y: float = 84.0) -> float:
    """Draw a distinctive creative chapter header strip."""
    pill = QtCore.QRectF(60, y, 58, 52)
    grad = QtGui.QLinearGradient(pill.topLeft(), pill.bottomRight())
    grad.setColorAt(0.0, QtGui.QColor("#ED6EA0"))
    grad.setColorAt(1.0, QtGui.QColor("#FBB03B"))
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(pill, 12, 12)

    p.setFont(_font(27, QtGui.QFont.Weight.ExtraBold))
    p.setPen(QtGui.QColor("#07080A"))
    p.drawText(pill, QtCore.Qt.AlignmentFlag.AlignCenter, num_str)

    p.setFont(_font(29, QtGui.QFont.Weight.Bold))
    p.setPen(QtGui.QColor("#0F172A"))
    p.drawText(QtCore.QRectF(132, y - 3, PAGE_W - 194, 34), QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, title)

    p.setFont(_font(17, QtGui.QFont.Weight.Normal))
    p.setPen(QtGui.QColor("#475569"))
    p.drawText(QtCore.QRectF(132, y + 31, PAGE_W - 194, 24), QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, subtitle)

    p.setPen(QtGui.QPen(QtGui.QColor("#E2E8F0"), 1.5))
    p.drawLine(QtCore.QPointF(60, y + 64), QtCore.QPointF(PAGE_W - 60, y + 64))
    return y + 76.0


def _draw_annotated_figure(p: QtGui.QPainter, img_path: str, caption: str, y: float, max_h: float = 780.0) -> float:
    """Draw an arrow-annotated screenshot framed cleanly with figure caption."""
    if not img_path or not os.path.exists(img_path):
        return y
    img = QtGui.QImage(img_path)
    if img.isNull():
        return y
    avail_w = PAGE_W - 120.0
    scale = min(avail_w / img.width(), max_h / img.height())
    dw, dh = img.width() * scale, img.height() * scale
    dx = (PAGE_W - dw) / 2.0

    # Subtle opaque drop shadow card (avoid QPdfWriter alpha bleed onto drawImage!)
    p.save()
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor("#DCE3EC"))
    p.drawRoundedRect(QtCore.QRectF(dx + 6, y + 6, dw, dh), 12, 12)
    p.restore()

    p.save()
    p.setOpacity(1.0)
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    p.drawImage(QtCore.QRectF(dx, y, dw, dh), img.convertToFormat(QtGui.QImage.Format.Format_RGB32))
    p.restore()

    # Caption strip
    p.setFont(_font(16, QtGui.QFont.Weight.DemiBold))
    p.setPen(QtGui.QColor("#475569"))
    p.drawText(
        QtCore.QRectF(60, y + dh + 8, PAGE_W - 120, 26),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        caption,
    )
    return y + dh + 42.0


def _draw_legend_grid(p: QtGui.QPainter, items: list[tuple[int, str, str, str]], y: float) -> float:
    """Draw a 2-column numbered explanation grid matching the arrow callouts on the screenshot."""
    col_w = (PAGE_W - 144.0) / 2.0
    row_h = 90.0
    cols = [60.0, 60.0 + col_w + 24.0]

    for idx, (num, title, desc, col_hex) in enumerate(items):
        col_i = idx % 2
        row_i = idx // 2
        rx = cols[col_i]
        ry = y + row_i * (row_h + 10.0)
        card = QtCore.QRectF(rx, ry, col_w, row_h)

        # Clean editorial card
        p.setPen(QtGui.QPen(QtGui.QColor("#E2E8F0"), 1.3))
        p.setBrush(QtGui.QColor("#F8FAFC"))
        p.drawRoundedRect(card, 10, 10)

        # Left color bar
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(col_hex))
        p.drawRoundedRect(QtCore.QRectF(rx, ry, 6, row_h), 3, 3)

        # Number badge
        p.drawEllipse(QtCore.QPointF(rx + 28, ry + 26), 14.0, 14.0)
        p.setFont(_font(17, QtGui.QFont.Weight.ExtraBold))
        p.setPen(QtGui.QColor("#07080A"))
        p.drawText(QtCore.QRectF(rx + 14.0, ry + 12.0, 28, 28), QtCore.Qt.AlignmentFlag.AlignCenter, str(num))

        # Title + explanation
        p.setFont(_font(17, QtGui.QFont.Weight.Bold))
        p.setPen(QtGui.QColor("#0F172A"))
        p.drawText(QtCore.QRectF(rx + 50, ry + 10, col_w - 60, 24), QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, title)

        p.setFont(_font(15, QtGui.QFont.Weight.Normal))
        p.setPen(QtGui.QColor("#334155"))
        p.drawText(
            QtCore.QRectF(rx + 50, ry + 36, col_w - 60, row_h - 42),
            QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.TextFlag.TextWordWrap,
            desc,
        )

    n_rows = (len(items) + 1) // 2
    return y + n_rows * (row_h + 10.0) + 10.0


def render_manual_to_device(device: QtGui.QPagedPaintDevice):
    """Render the complete 8-page illustrated Star-Light manual to any QPdfWriter or QPrinter."""
    device.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
    device.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Unit.Millimeter)

    annotated = ensure_annotated_screenshots(force=False)
    total_pages = 8

    p = QtGui.QPainter(device)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
    p.setWindow(0, 0, PAGE_W, PAGE_H)

    # ==================== PAGE 1: FULL-BLEED BLACK COVER ====================
    _draw_cover_page(p)

    # ==================== PAGE 2: TOC, ARCHITECTURE & INSTALLATION ====================
    device.newPage()
    _draw_interior_chrome(p, "01 • Overview, Architecture & Setup", 2, total_pages)
    y = _draw_section_banner(
        p, "01", "Overview, Architecture & Quick Start",
        "Minimal 3-dependency desktop suite with startup SHA-256 integrity verification",
    )

    intro_html = f"""
    <div style="font-family:'Noto Sans'; color:#1E293B; font-size:18px; line-height:1.55;">
      <p><b>Star-Light v{__version__}</b> unifies five core space-science domains inside a single native
      <b>PyQt6 + PyQtGraph + NumPy</b> desktop workbench: upper-atmosphere composition modeling
      (NRLMSISE-00), solar space-weather forecasting, astrodynamics &amp; orbital perturbation mechanics,
      real-time UTC-synced NORAD TLE satellite tracking, and astronomical image photometry.</p>

      <table width="100%" cellspacing="0" cellpadding="10" style="border-collapse:collapse; margin-top:16px; font-size:16px;">
        <tr style="background:#0F172A; color:#F8FAFC;">
          <th align="left" width="12%">Page</th>
          <th align="left" width="38%">Chapter</th>
          <th align="left" width="50%">Highlights</th>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>01</b></td><td>Cover Page</td><td>Star-Light v{__version__} Edition &amp; Metadata</td>
        </tr>
        <tr>
          <td><b>02</b></td><td>Overview, Setup &amp; Startup</td><td>Installation, 3-Package Stack, SHA-256 Splash &amp; SeaSky Events</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>03</b></td><td>Earth Atmosphere &amp; Solar</td><td>Annotated UI Arrows, NRLMSISE-00, T.S.E / ARIMA / SARIMA / LSTM</td>
        </tr>
        <tr>
          <td><b>04</b></td><td>Orbit &amp; Perturbations</td><td>Annotated 3D Globe, Zonal Harmonics J2–J6, Drag+Oblateness &amp; Maneuvers</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>05</b></td><td>Live Satellite TLE Tracker</td><td>Annotated Real-Time 1× ISS Tracker, Terminator, Footprint &amp; Telemetry</td>
        </tr>
        <tr>
          <td><b>06</b></td><td>Astronomical Imaging</td><td>Annotated Dual-Crop Extinction, Stellar Parallax &amp; Supernova Photometry</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>07</b></td><td>Forecasting &amp; Physics Reference</td><td>3-Stage Holt-Winters, Zonal Harmonics, Maneuvers &amp; PDF Workflow</td>
        </tr>
        <tr>
          <td><b>08</b></td><td>Crash Explanation &amp; Recovery</td><td>Complete Diagnostic Matrix for Startup, Qt, Orbit, TLE &amp; CSV Errors</td>
        </tr>
      </table>

      <h3 style="color:#B8326A; font-size:21px; margin-top:26px; margin-bottom:8px;">One-Command Cross-Platform Installation</h3>
      <table width="100%" cellspacing="0" cellpadding="12" style="border-collapse:collapse; font-size:16px;">
        <tr style="background:#0B0F17; color:#E2E8F0;">
          <td width="50%" style="border:1px solid #334155;">
            <b style="color:#FBB03B;">Linux / macOS</b><br/>
            <code>chmod +x install.sh &amp;&amp; ./install.sh</code><br/>
            <code>.venv/bin/python main.py</code>
          </td>
          <td width="50%" style="border:1px solid #334155;">
            <b style="color:#40E0D0;">Windows (PowerShell / CMD)</b><br/>
            <code>install.bat</code><br/>
            <code>.venv\\Scripts\\python main.py</code>
          </td>
        </tr>
      </table>

      <h3 style="color:#B8326A; font-size:21px; margin-top:26px; margin-bottom:8px;">Startup Lifecycle &amp; Integrity Protection</h3>
      <ul style="margin-top:4px;">
        <li><b>Theme-Matched Splash &amp; SHA-256 Check:</b> On every startup, Star-Light verifies project directories
            and compares every tracked code, UI, and asset file against <code>checksums.json</code>. Any missing
            or modified file is reported immediately before entering the main workspace.</li>
        <li><b>Monthly Astronomical Events Popup:</b> Fetches the current month's celestial calendar from
            <code>seasky.org</code> on launch with automatic offline fallback to <code>temp/astro_events_cache.json</code>.</li>
        <li><b>Minimal Dependency Footprint:</b> Only <code>PyQt6</code>, <code>pyqtgraph</code>, and <code>numpy</code>
            are required (optional <code>torch</code> enables GPU LSTM training; otherwise the built-in vectorized NumPy LSTM runs automatically).</li>
        <li><b>Background Tasks &amp; Notifications:</b> Heavy calculations run off the UI thread (<code>QThread</code>)
            and trigger a compact completion toast notification when finished.</li>
      </ul>
    </div>
    """
    _draw_html_block(p, intro_html, 60, y, PAGE_W - 120, PAGE_H - y - 90)

    # ==================== PAGE 3: ATMOSPHERE & SOLAR (ANNOTATED) ====================
    device.newPage()
    _draw_interior_chrome(p, "02 • Atmosphere & Solar Activity", 3, total_pages)
    y = _draw_section_banner(
        p, "02", "Earth Atmosphere & Solar Activity Modules",
        "NRLMSISE-00 composition (100–1000 km), solar indices, 4 forecasting engines & embedded PDF reports",
    )
    y = _draw_annotated_figure(
        p, annotated.get("fig1_atmosphere.png", ""),
        "Figure 1 — Atmosphere Tab annotated walkthrough (arrows 1–8 highlight every operational zone).",
        y, max_h=780.0,
    )
    y = _draw_legend_grid(
        p,
        [
            (1, "Vertical Module Navigation", "Switch seamlessly between Atmosphere, Solar Activity, Orbit, Live Satellite, and Image Processing.", "#FBB03B"),
            (2, "Data Source & Manual CSV", "Use built-in 1965–present data or switch to Manual to load custom CSVs with Decompose & ACF/PACF.", "#ED6EA0"),
            (3, "Date, Altitude & Species", "Select target date, 100–1000 km height, Lat/Lon, and 9 NRLMSISE-00 properties (Density, T, O, O₂, N, N₂, He, H, Ar).", "#40E0D0"),
            (4, "Method & Hyperparameters", "Active forecasting engine (T.S.E, ARIMA, SARIMA, LSTM) controlled in Edit → Preferences with live parameter spinboxes.", "#FBB03B"),
            (5, "Result, Plot & Paper PDF", "Run async computation, render interactive PyQtGraph charts, or preview/print an embedded PDF report via Paper.", "#ED6EA0"),
            (6, "Interactive Forecast & Crosshair", "Hover anywhere on the observed (orange) or forecast (cyan) curve for live date & value readouts; use 6M/1Y/5Y/All or ⤓ PNG.", "#40E0D0"),
            (7, "Mini Overview Range Slider", "Drag the shaded selection handles on the bottom overview timeline to zoom smoothly into any historical or predicted span.", "#FBB03B"),
            (8, "Satellite Class Recommendations", "Pick a spacecraft class (Femto–Large) to compute drag exposure, atomic oxygen flux, thermal risk & shielding guidance.", "#ED6EA0"),
        ],
        y,
    )

    solar_note = """
    <div style="font-family:'Noto Sans'; background:#FFF7ED; border-left:5px solid #F59E0B; padding:12px 16px; font-size:16px; color:#1E293B;">
      <b>Solar Activity Tab:</b> Shares the same intuitive workflow for <b>SSN</b>, <b>F10.7</b>, <b>Irradiance</b> (inclination-adjusted),
      and <b>CME</b> parameters on monthly or daily timelines, with spacecraft space-weather shielding advice and TXT/CSV export.
    </div>
    """
    _draw_html_block(p, solar_note, 60, y + 6, PAGE_W - 120, 110)

    # ==================== PAGE 4: ORBIT MODULE (ANNOTATED) ====================
    device.newPage()
    _draw_interior_chrome(p, "03 • Orbit, Perturbations & Maneuvers", 4, total_pages)
    y = _draw_section_banner(
        p, "03", "Orbit Module: 3D Globe, Perturbations & Maneuvers",
        "2D/3D textured globe, debris screening, Zonal Harmonics J2–J6, Drag+Oblateness & Δv maneuver planner",
    )
    y = _draw_annotated_figure(
        p, annotated.get("fig2_orbit.png", ""),
        "Figure 2 — Orbit Tab displaying a 3D orbital groundtrack wrapped onto the shaded Blue Marble Earth sphere.",
        y, max_h=780.0,
    )
    y = _draw_legend_grid(
        p,
        [
            (1, "Orbit Analysis Mode", "Choose Groundtrack, Propagate (real-time 1× playback), Debris (±5 km SMA), Lifetime / Perturbations, or Maneuver.", "#FBB03B"),
            (2, "Orbital Elements / R-V State", "Configure Classic Keplerian elements (a, e, i, Ω, ω, ν), epoch, or 3D Cartesian R/V vectors, plus Maneuver/Zonal inputs.", "#40E0D0"),
            (3, "View Reset & PNG Export", "Re-center the 3D globe camera (↺) or export the current 2D/3D orbit, perturbation dashboard, or maneuver diagram.", "#ED6EA0"),
            (4, "Result, Plot & Paper PDF", "Compute analytical & RK4 metrics, render charts/globes, or embed the summary and figure into an instant PDF report.", "#ED6EA0"),
            (5, "Interactive 3D Earth Sphere", "Pure-NumPy shaded sphere textured with paints/earth.jpg (zero PyOpenGL): drag with mouse to rotate, scroll to zoom.", "#40E0D0"),
            (6, "Satellite Recommendations", "Selecting a class syncs Mass & Area and outputs live regime (VLEO–GEO), ballistic Bc, J2 drift, lifetime & debris risk.", "#FBB03B"),
        ],
        y,
    )

    orbit_cards = """
    <div style="font-family:'Noto Sans'; font-size:15px; color:#1E293B;">
      <table width="100%" cellspacing="0" cellpadding="10" style="border-collapse:collapse;">
        <tr style="background:#0F172A; color:#F8FAFC;">
          <th align="left" width="33%">Zonal Harmonics (Oblateness)</th>
          <th align="left" width="34%">Combined Drag + Oblateness</th>
          <th align="left" width="33%">Orbital Maneuver Planner</th>
        </tr>
        <tr style="background:#F8FAFC;">
          <td style="border:1px solid #CBD5E1;">WGS-84/EGM96 presets: <code>J2 Only</code>, <code>J2+J3</code>, <code>J2+J3+J4</code>, <code>Full J2–J6</code>. Analytical SSO &amp; critical inclination checks + 4-panel RK4 plots.</td>
          <td style="border:1px solid #CBD5E1;">Simultaneous RK4 integration coupling NRLMSISE-00 drag and J2–J6 oblateness to track coupled altitude decay &amp; RAAN/ArgP precession.</td>
          <td style="border:1px solid #CBD5E1;"><b>Hohmann</b>, <b>Bi-Elliptic</b>, <b>Plane Change</b> (pure &amp; combined), and <b>Phasing Rendezvous</b> with burn Δv, Tsiolkovsky propellant &amp; 2D burn plots.</td>
        </tr>
      </table>
    </div>
    """
    _draw_html_block(p, orbit_cards, 60, y + 6, PAGE_W - 120, 175)

    # ==================== PAGE 5: LIVE SATELLITE (ANNOTATED) ====================
    device.newPage()
    _draw_interior_chrome(p, "04 • Live Real-Time TLE Tracker", 5, total_pages)
    y = _draw_section_banner(
        p, "04", "Live Satellite Real-Time TLE Tracker",
        "True 1× orbital speed synced to UTC via J2 secular precession & IAU-1982 GMST rotation",
    )
    y = _draw_annotated_figure(
        p, annotated.get("fig3_live_satellite.png", ""),
        "Figure 3 — Live Satellite Tab tracking ISS (ZARYA) in real time with solar terminator, visibility cone & live telemetry.",
        y, max_h=780.0,
    )
    y = _draw_legend_grid(
        p,
        [
            (1, "Preset Satellites & View Mode", "Pick ISS, Hubble, NOAA-19, Sentinel-2A, GPS, Molniya, or GEO, and toggle instantly between 2D Earth Map and 3D Globe.", "#FBB03B"),
            (2, "Live UTC Telemetry Banner", "Continuously displays NORAD ID, UTC clock, sub-satellite Lat/Lon, Altitude (km), Speed (km/s), Period (min) & Inclination.", "#40E0D0"),
            (3, "Real-Time 1× Speed & UTC Sync", "Tracks at exact 1× orbital velocity (or 10×–300× time warp), with Lock Globe camera follow, Pause, and Sync UTC Now.", "#ED6EA0"),
            (4, "Custom TLE & PNG Snapshot", "Paste any standard 2-line NORAD TLE from CelesTrak or Space-Track, click Track TLE, or save snapshots via Save Live PNG.", "#FBB03B"),
            (5, "2D Map & Solar Terminator", "Renders real Blue Marble Earth (paints/earth.jpg), past/future groundtrack arcs, and the live day/night solar terminator.", "#40E0D0"),
            (6, "Ground Visibility Footprint", "Cyan visibility cone around the live spacecraft marker shows the exact Earth surface region currently in line of sight.", "#FBB03B"),
            (7, "Live Altitude & Speed Plots", "Dual synchronized PyQtGraph telemetry traces charting real-time orbital altitude and velocity variation along the orbit.", "#ED6EA0"),
        ],
        y,
    )

    live_tip = """
    <div style="font-family:'Noto Sans'; background:#F0FDFA; border-left:5px solid #0D9488; padding:12px 16px; font-size:16px; color:#1E293B;">
      <b>Accuracy Tip:</b> For LEO spacecraft like ISS, refresh TLE lines every 3–7 days from CelesTrak to keep sub-satellite
      groundtrack alignment tight against atmospheric drag variations, then click <b>Sync UTC Now</b>.
    </div>
    """
    _draw_html_block(p, live_tip, 60, y + 6, PAGE_W - 120, 100)

    # ==================== PAGE 6: IMAGE PROCESSING (ANNOTATED) ====================
    device.newPage()
    _draw_interior_chrome(p, "05 • Astronomical Image Processing", 6, total_pages)
    y = _draw_section_banner(
        p, "05", "Astronomical Image Processing Module",
        "Pure PyQt6 + NumPy dual-region photometry for Interstellar Extinction, Parallax & Supernovae",
    )
    y = _draw_annotated_figure(
        p, annotated.get("fig4_image_processing.png", ""),
        "Figure 4 — Image Processing Tab analyzing Interstellar Extinction across equal-width Region 1 & Region 2 nebula crops.",
        y, max_h=780.0,
    )
    y = _draw_legend_grid(
        p,
        [
            (1, "Principle of Study", "Switch between Interstellar Extinction (τ, Aλ, SNR), Stellar Parallax (distance in pc/ly), and Supernova Photometry (Δm).", "#ED6EA0"),
            (2, "Multi-Frame Image Loader", "Load 1 to 3 astronomical frames (PNG, JPG, BMP, TIFF) via the + buttons; images scale cleanly to equal-width dual viewers.", "#40E0D0"),
            (3, "Equal-Width Crop Viewers", "Click and drag directly on Region 1 (target/nebula interior) and Region 2 (reference sky/second epoch) to define exact ROIs.", "#FBB03B"),
            (4, "Plate Scale (arcsec/px)", "Set your telescope + camera plate scale in arcseconds per pixel for exact astrometric Stellar Parallax distance conversion.", "#ED6EA0"),
            (5, "Analyze, Plot & Reset Controls", "Run quantitative photometry, plot comparative histograms or centroid shifts, reset crop boxes, or clear all frames.", "#FBB03B"),
            (6, "Photometric Summary & Status", "Displays mean, median, std-dev, transmission ratio, optical depth τ, extinction mag, SNR, and completion progress bar.", "#40E0D0"),
            (7, "Comparative Intensity Histogram", "Interactive PyQtGraph luminance distribution (0–255) comparing Region 1 vs Region 2 with zoom reset and PNG export.", "#ED6EA0"),
        ],
        y,
    )

    # ==================== PAGE 7: MATHEMATICAL MODELS & WORKFLOWS ====================
    device.newPage()
    _draw_interior_chrome(p, "06 • Scientific Models & Preferences", 7, total_pages)
    y = _draw_section_banner(
        p, "06", "Scientific Models, Preferences & PDF Reports",
        "Algorithms, equations, global preferences, and built-in paper export pipeline",
    )
    models_html = """
    <div style="font-family:'Noto Sans'; color:#1E293B; font-size:17px; line-height:1.52;">
      <h3 style="color:#B8326A; font-size:21px; margin-top:4px; margin-bottom:8px;">A. Time-Series Forecasting Engines</h3>
      <table width="100%" cellspacing="0" cellpadding="10" style="border-collapse:collapse; font-size:15.5px;">
        <tr style="background:#0F172A; color:#F8FAFC;">
          <th align="left" width="18%">Method</th>
          <th align="left" width="44%">Implementation</th>
          <th align="left" width="38%">Best Use Case</th>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>T.S.E</b></td>
          <td>3-stage vectorized pure-NumPy Holt-Winters: full (itr+1)³ vectorized grid (including 0 &amp; 1 boundaries) &rarr; 5&times;5&times;5 local zoom &rarr; scale-invariant bounded Nelder-Mead.</td>
          <td>Strong cyclic solar &amp; atmospheric series (11-year solar cycle, seasonal trends) from 10<sup>&minus;15</sup> density to 10<sup>8</sup> flux.</td>
        </tr>
        <tr>
          <td><b>ARIMA</b></td>
          <td>Pure-NumPy differencing + Yule-Walker / least-squares AR + MA residual recursion.</td>
          <td>Non-seasonal trends and short-to-medium horizon smooth extrapolation.</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>SARIMA</b></td>
          <td>Seasonal + non-seasonal differencing with 7-parameter <code>(p, d, q, P, D, Q, s)</code> specification.</td>
          <td>Multi-period datasets with pronounced repeating seasonal signatures.</td>
        </tr>
        <tr>
          <td><b>LSTM</b></td>
          <td>Deep sequence neural network: uses PyTorch when installed, or built-in vectorized NumPy Adam BPTT + automatic log<sub>10</sub> scaling for multi-decade data.</td>
          <td>Nonlinear dynamics and complex multi-cycle solar/thermospheric patterns.</td>
        </tr>
      </table>

      <h3 style="color:#B8326A; font-size:21px; margin-top:22px; margin-bottom:8px;">B. High-Fidelity Astrodynamics, Atmosphere &amp; Photometry</h3>
      <table width="100%" cellspacing="0" cellpadding="9" style="border-collapse:collapse; font-size:14.8px;">
        <tr style="background:#0F172A; color:#F8FAFC;">
          <th align="left" width="26%">Scientific Domain</th>
          <th align="left" width="74%">Physical Formulation &amp; Numerical Engine</th>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>Full-Force Orbit RK4(5)</b></td>
          <td>Adaptive Dormand-Prince RK4(5) over the <b>WGS-84 ellipsoid</b> coupling J<sub>2</sub>–J<sub>6</sub> zonal harmonics, dynamic <b>NRLMSISE-00</b> drag (F10.7/Ap/LST), <b>SRP</b> with conical Earth umbra/penumbra shadow, and <b>Sun/Moon</b> 3rd-body gravity.</td>
        </tr>
        <tr>
          <td><b>Orbital Maneuvers &amp; Twin</b></td>
          <td>Hohmann, Bi-Elliptic, Plane Change, Phasing, universal-variable <b>Lambert</b> intercept, Edelbaum <b>Low-Thrust Spiral</b>, and the end-to-end <b>Mission Digital Twin</b> (Solar &rarr; NRLMSISE-00 AO Fluence &rarr; Full-Force RK45 &rarr; Annual Station-Keeping &Delta;v).</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>SGP4 TLE &amp; Pass Skyplot</b></td>
          <td>Brouwer mean-to-osculating elements + B* drag + J2/J4 + WGS-84 geodetic tracking, one-click <b>CelesTrak</b> TLE fetch, and 24h Ground-Station <b>Az/El Polar Skyplot</b> with AOS/TCA/LOS &amp; UHF Doppler shift.</td>
        </tr>
        <tr>
          <td><b>Atmosphere &amp; Uncertainty</b></td>
          <td>Vertical 100–1000 km profiles (Day/Night diurnal bulge, scale height H, mean molecular mass M&#772;), corrected mass density vs. RAM mass flux &amp; 1-year AO fluence, plus <b>95% confidence bands</b> &amp; RMSE/MAE/MAPE/R&sup2; backtest cards.</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td><b>FITS &amp; PSF Photometry</b></td>
          <td>Pure-NumPy <b>FITS</b> reader (asinh stretch + linear ADU), IEC sRGB linearization, multi-band RGB dust reddening E(B&minus;V), sigma-clipped sky annulus aperture photometry, and sub-pixel <b>2D Gaussian PSF</b> centroid &amp; FWHM seeing.</td>
        </tr>
      </table>

      <h3 style="color:#B8326A; font-size:21px; margin-top:18px; margin-bottom:6px;">C. Global Preferences &amp; Embedded PDF Papers</h3>
      <ul>
        <li><b>Edit &rarr; Preferences:</b> Toggle Dark / Light mode globally, switch active forecasting engine, set monthly vs. daily solar timeline, and adjust Qt style &amp; typography.</li>
        <li><b>Paper Button (Embedded Viewer):</b> Generates an A4 PDF report via <code>PyQt6.QtGui.QPdfWriter</code> and renders it right inside the tab's graph layout with compact controls (<code>&larr; Graph</code>, <code>&minus;</code>, <code>Fit</code>, <code>+</code>, <code>Print</code>, <code>PDF</code>).</li>
        <li><b>Menu Exports:</b> Export tabular series via <b>File &rarr; Save as (CSV / TXT)</b>, active charts via <b>File &rarr; Export &rarr; Graph (PNG)</b>, and verify file integrity anytime via <b>Help &rarr; Verify Project Checksums</b>.</li>
      </ul>
    </div>
    """
    _draw_html_block(p, models_html, 60, y, PAGE_W - 120, PAGE_H - y - 90)

    # ==================== PAGE 8: CRASH EXPLANATION & RECOVERY GUIDE ====================
    device.newPage()
    _draw_interior_chrome(p, "07 • Crash Explanation & Recovery Guide", 8, total_pages)
    y = _draw_section_banner(
        p, "07", "Crash Explanation, Diagnostics & Recovery Guide",
        "Clear explanations of errors, warnings, and step-by-step recovery procedures",
    )
    crash_html = """
    <div style="font-family:'Noto Sans'; color:#1E293B; font-size:16px; line-height:1.48;">
      <div style="background:#FEF2F2; border-left:5px solid #DC2626; padding:12px 16px; margin-bottom:16px;">
        <b style="color:#991B1B;">First-Response Recovery Checklist:</b>
        (1) Launch Star-Light from the repository root so <code>paints/</code>, <code>data/</code>, and <code>ui/</code> paths resolve.
        (2) Click <b>Edit &rarr; Clear Cache</b> if stale results persist after changing preferences.
        (3) Run <code>python3 -m methods.integrity --verify</code> to confirm no project files are corrupted or missing.
      </div>

      <table width="100%" cellspacing="0" cellpadding="9" style="border-collapse:collapse; font-size:14.5px;">
        <tr style="background:#0F172A; color:#F8FAFC;">
          <th align="left" width="26%">Error / Crash Symptom</th>
          <th align="left" width="34%">Why It Happens (Root Cause)</th>
          <th align="left" width="40%">How to Fix &amp; Recover</th>
        </tr>
        <tr style="background:#F8FAFC;">
          <td style="border:1px solid #CBD5E1;"><b>Startup Splash:</b><br/><code>Checksum Verification Warning</code> (Modified / Missing files)</td>
          <td style="border:1px solid #CBD5E1;">Tracked source, QSS, asset, or data files changed after <code>checksums.json</code> was built, or a required file was moved/deleted.</td>
          <td style="border:1px solid #CBD5E1;">Inspect the listed paths. If changes were intentional, regenerate the manifest:<br/><code>python3 -m methods.integrity --generate</code><br/>then confirm with <code>--verify</code>.</td>
        </tr>
        <tr>
          <td style="border:1px solid #CBD5E1;"><b>Launch Crash:</b><br/><code>ModuleNotFoundError: PyQt6 / pyqtgraph / numpy</code></td>
          <td style="border:1px solid #CBD5E1;">Launched using a system Python without the 3 required packages or outside the virtual environment.</td>
          <td style="border:1px solid #CBD5E1;">Run <code>./install.sh</code> (Linux/macOS) or <code>install.bat</code> (Windows), or install directly with <code>pip install -r requirements.txt</code>.</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td style="border:1px solid #CBD5E1;"><b>Qt Platform / Display Crash:</b><br/><code>Could not load Qt platform plugin "xcb"</code> or Wayland DPR warning</td>
          <td style="border:1px solid #CBD5E1;">Missing X11/OpenGL runtime libraries on minimal Linux desktops, or mixed Wayland fractional scaling.</td>
          <td style="border:1px solid #CBD5E1;">Install <code>libxcb-cursor0</code> &amp; <code>libegl1</code>, or force X11:<br/><code>QT_QPA_PLATFORM=xcb python3 main.py</code>.<br/>For headless CI tests use <code>QT_QPA_PLATFORM=offscreen</code>.</td>
        </tr>
        <tr>
          <td style="border:1px solid #CBD5E1;"><b>Orbit Maneuver Error:</b><br/><code>Phasing orbit perigee enters atmosphere</code> / <code>r &le; 6378.1 km</code></td>
          <td style="border:1px solid #CBD5E1;">Physically impossible transfer geometry: entering altitude instead of geocentric radius, or closing a large phase angle in 1 LEO revolution (dipping perigee &lt;100 km).</td>
          <td style="border:1px solid #CBD5E1;">Always enter <b>geocentric radius</b> (<code>6378 + altitude</code>). For Phasing, increase <b>Periods</b> (e.g., 3–6 revs). For Bi-Elliptic, keep <code>rb &gt; max(r1, r2)</code>.</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td style="border:1px solid #CBD5E1;"><b>Live Satellite Error:</b><br/><code>Invalid TLE</code> or drifted groundtrack</td>
          <td style="border:1px solid #CBD5E1;">Truncated TLE lines, missing leading <code>1 </code> / <code>2 </code> line prefixes, or an outdated TLE epoch (weeks old in LEO).</td>
          <td style="border:1px solid #CBD5E1;">Paste both full 69-character lines from CelesTrak / Space-Track, click <b>Track TLE</b>, then press <b>Sync UTC Now</b>.</td>
        </tr>
        <tr>
          <td style="border:1px solid #CBD5E1;"><b>Forecast / CSV Error:</b><br/><code>SARIMA requires 7 integers</code> or CSV parse error</td>
          <td style="border:1px solid #CBD5E1;">Incomplete SARIMA box, non-numeric text cells, wrong 1-based column index, or dataset shorter than 2&times;Seasonality.</td>
          <td style="border:1px solid #CBD5E1;">Enter 7 integers (<code>2, 1, 0, 1, 1, 0, 12</code>). In Manual CSV, keep Date in Col 1, numeric values in Col &ge; 2, and Seasonality &le; half the row count.</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td style="border:1px solid #CBD5E1;"><b>Paper / Globe Asset Error:</b><br/><code>Click Plot first</code> or blank Earth background</td>
          <td style="border:1px solid #CBD5E1;"><b>Paper</b> clicked before a graph was rendered, or <code>paints/earth.jpg</code> missing/moved.</td>
          <td style="border:1px solid #CBD5E1;">Click <b>Plot</b> before clicking <b>Paper</b>. Verify <code>paints/earth.jpg</code> exists inside the <code>paints/</code> directory.</td>
        </tr>
        <tr>
          <td style="border:1px solid #CBD5E1;"><b>Startup Events Offline:</b><br/><code>Unable to fetch live events right now</code></td>
          <td style="border:1px solid #CBD5E1;">No network access, proxy/firewall blocking <code>seasky.org</code>, or remote timeout (&gt;8s).</td>
          <td style="border:1px solid #CBD5E1;">The app automatically falls back to <code>temp/astro_events_cache.json</code>. Reconnect and click <b>Refresh</b> when online.</td>
        </tr>
        <tr style="background:#F8FAFC;">
          <td style="border:1px solid #CBD5E1;"><b>Slow Calculation / Freeze Perception</b></td>
          <td style="border:1px solid #CBD5E1;">Very high LSTM epochs (&gt;150), long RK4 propagation (&gt;100 days), or high <code>itr</code>.</td>
          <td style="border:1px solid #CBD5E1;">Heavy tasks run in background threads with a wait cursor and completion toast. Use <code>itr = 15–25</code> and LSTM <code>Ep = 25–50</code> for fast, accurate results.</td>
        </tr>
      </table>

      <div style="background:#FFF7ED; border-left:5px solid #F59E0B; padding:10px 14px; margin-top:14px;">
        <b>Reporting Unhandled Crashes:</b> Copy the full terminal traceback, your OS/Python version, active tab, and
        input values, then submit an issue via <code>.github/ISSUE_TEMPLATE/bug_report.md</code>.
      </div>
    </div>
    """
    _draw_html_block(p, crash_html, 60, y, PAGE_W - 120, PAGE_H - y - 90)

    p.end()


def build_manual_pdf(output_path: str = MANUAL_PDF_PATH, regenerate_annotations: bool = True) -> str:
    """Generate paints/Manual.pdf with full-bleed black cover, arrow-annotated figures & crash guide."""
    ensure_annotated_screenshots(force=regenerate_annotations)
    abs_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)

    writer = QtGui.QPdfWriter(abs_path)
    writer.setTitle(f"Star-Light v{__version__} Official User Manual")
    writer.setCreator("Star-Light PyQt6 Documentation Engine")
    writer.setResolution(150)
    render_manual_to_device(writer)
    return abs_path


class ManualDialog(QtWidgets.QDialog):
    """Embedded in-app Star-Light User Manual dialog (linked to Help -> User Manual)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Star-Light v{__version__} — Official User Manual")
        self.setWindowIcon(QtGui.QIcon("paints/star.png"))
        self.resize(940, 740)
        ensure_annotated_screenshots(force=False)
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
        title = QtWidgets.QLabel(f"Star-Light v{__version__} Official User Manual")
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
        self._printer.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Unit.Millimeter)
        self._preview = QtPrintSupport.QPrintPreviewWidget(self._printer, self)
        self._preview.paintRequested.connect(render_manual_to_device)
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
            render_manual_to_device(printer)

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
