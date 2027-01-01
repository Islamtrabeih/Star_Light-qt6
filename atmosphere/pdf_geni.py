"""Pure-PyQt6 PDF report generator for Atmosphere tab (no fpdf required)."""

from __future__ import annotations

from methods.pdf_tools import generate_report_pdf


def report_geni(prop, start, end, info, graph):
    pdf_path, doc_html = generate_report_pdf(
        output_path="temp/Atmosphere_Report.pdf",
        report_title="Star-Light Atmosphere Report",
        section_a=f"A. Atmospheric Features of {prop} ({start} – {end})",
        info_text=info,
        section_b=f"B. Time Series Visualization of {prop}",
        graph_png_path=graph,
    )
    return pdf_path, doc_html
