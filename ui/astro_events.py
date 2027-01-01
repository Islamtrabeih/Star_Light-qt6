"""Startup Astronomical Events popup fetching current month's calendar from SeaSky.org (pure PyQt6 + stdlib)."""

from __future__ import annotations

import calendar
import configparser
import datetime
import html as html_lib
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from PyQt6 import QtCore, QtGui, QtWidgets

SEASKY_URL = "https://www.seasky.org/astronomy/astronomy-calendar-current.html"
CACHE_PATH = "temp/astro_events_cache.json"

_MONTH_NAMES = [calendar.month_name[m] for m in range(1, 13)]


class _SeaSkyParser(HTMLParser):
    """Extract structured (date, title, description) events from SeaSky's astronomy calendar HTML."""

    def __init__(self):
        super().__init__()
        self._in_li = False
        self._in_p = False
        self._cur_class = ""
        self._cur_date = []
        self._cur_title = []
        self._cur_desc = []
        self._block_text = []
        self.events: list[dict[str, str]] = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        cls = (attr_map.get("class") or "").lower()
        if tag == "li":
            self._in_li = True
            self._cur_date, self._cur_title, self._cur_desc, self._block_text = [], [], [], []
        elif tag == "p" and not self._in_li:
            self._in_p = True
            self._cur_date, self._cur_title, self._cur_desc, self._block_text = [], [], [], []
        elif tag == "span":
            if "date" in cls:
                self._cur_class = "date"
            elif "title" in cls:
                self._cur_class = "title"

    def handle_endtag(self, tag):
        if tag == "span":
            self._cur_class = ""
        elif (tag == "li" and self._in_li) or (tag == "p" and self._in_p):
            self._flush_block()
            if tag == "li":
                self._in_li = False
            else:
                self._in_p = False

    def handle_data(self, data):
        if not (self._in_li or self._in_p):
            return
        if self._cur_class == "date":
            self._cur_date.append(data)
        elif self._cur_class == "title":
            self._cur_title.append(data)
        else:
            self._cur_desc.append(data)
        self._block_text.append(data)

    def _flush_block(self):
        date_s = " ".join("".join(self._cur_date).split()).strip(" -:")
        title_s = " ".join("".join(self._cur_title).split()).strip(" -.:")
        desc_s = " ".join("".join(self._cur_desc).split()).strip(" -:")

        if date_s and title_s:
            self.events.append({"date": date_s, "title": title_s, "description": desc_s})
            return

        # Fallback regex for plain-text blocks like "January 3, 4 - Quadrantids Meteor Shower. The Quadrantids..."
        raw = " ".join("".join(self._block_text).split())
        m = re.match(
            r"^((?:" + "|".join(_MONTH_NAMES) + r")\s+\d{1,2}(?:\s*[,&-]\s*\d{1,2})?)\s*[-–:]\s*([^.]+?)(?:\.\s*(.*))?$",
            raw,
        )
        if m:
            self.events.append({
                "date": m.group(1).strip(),
                "title": m.group(2).strip(),
                "description": (m.group(3) or "").strip(),
            })


def parse_seasky_month_events(html_text: str, month_name: str) -> list[dict[str, str]]:
    """Parse SeaSky HTML and filter events belonging to `month_name` (e.g., 'January')."""
    parser = _SeaSkyParser()
    parser.feed(html_lib.unescape(html_text))
    month_low = month_name.lower()
    filtered = [ev for ev in parser.events if ev["date"].lower().startswith(month_low)]

    # Deduplicate by (date, title)
    seen = set()
    unique = []
    for ev in filtered:
        key = (ev["date"], ev["title"])
        if key not in seen:
            seen.add(key)
            unique.append(ev)
    return unique


def fetch_current_month_events(url: str = SEASKY_URL, month_name: str | None = None) -> tuple[list[dict[str, str]], str]:
    """Fetch current month astronomical events from SeaSky (with local JSON cache fallback)."""
    now = datetime.datetime.now()
    month = month_name or calendar.month_name[now.month]
    cache_key = f"{now.year}-{now.month:02d}"

    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Star-Light/1.0",
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw_bytes = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            page_html = raw_bytes.decode(charset, errors="replace")

        events = parse_seasky_month_events(page_html, month)
        if events:
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            with open(CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump({"month_key": cache_key, "month": month, "events": events}, f, indent=2)
            return events, "live"
        return [], "empty"
    except Exception as exc:
        # Offline fallback to cached month events if available
        if os.path.exists(CACHE_PATH):
            try:
                with open(CACHE_PATH, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                if cached.get("month_key") == cache_key and cached.get("events"):
                    return cached["events"], "cache"
            except Exception:
                pass
        return [], f"offline: {exc}"


class _FetchWorker(QtCore.QThread):
    loaded = QtCore.pyqtSignal(list, str)

    def __init__(self, month_name: str, parent=None):
        super().__init__(parent)
        self._month_name = month_name

    def run(self):
        events, source = fetch_current_month_events(SEASKY_URL, self._month_name)
        self.loaded.emit(events, source)


class AstroEventsDialog(QtWidgets.QDialog):
    """Startup popup displaying this month's astronomical events grabbed from SeaSky.org."""

    def __init__(self, parent=None):
        super().__init__(parent)
        now = datetime.datetime.now()
        self._month_name = calendar.month_name[now.month]
        self._year = now.year
        self.dark = self._read_dark_mode()

        self.setWindowTitle(f"Astronomical Events — {self._month_name} {self._year}")
        self.setWindowIcon(QtGui.QIcon("paints/star.png"))
        self.resize(620, 440)
        self._build_ui()
        self._start_fetch()

    @staticmethod
    def _read_dark_mode() -> bool:
        cfg = configparser.ConfigParser()
        cfg.read("ui/conf.ini")
        return cfg["Config1"].get("darkmode", "True") == "True" if "Config1" in cfg else True

    def _build_ui(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        header = QtWidgets.QLabel(f"Celestial & Astronomical Events — {self._month_name} {self._year}")
        header.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        header.setStyleSheet(
            "font-size: 16px; font-weight: 700; color: #FBB03B;"
            if self.dark
            else "font-size: 16px; font-weight: 700; color: #D64B82;"
        )
        lay.addWidget(header)

        self.status_lbl = QtWidgets.QLabel(f"Fetching events from {SEASKY_URL} ...")
        self.status_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setStyleSheet("font-size: 11px; color: #94A3B8;" if self.dark else "font-size: 11px; color: #475569;")
        lay.addWidget(self.status_lbl)

        self.browser = QtWidgets.QTextBrowser(self)
        self.browser.setOpenExternalLinks(True)
        lay.addWidget(self.browser, stretch=1)

        btn_row = QtWidgets.QHBoxLayout()
        self.refresh_btn = QtWidgets.QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self._start_fetch)
        btn_row.addWidget(self.refresh_btn)

        btn_row.addStretch()

        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

    def _start_fetch(self):
        self.refresh_btn.setEnabled(False)
        self.status_lbl.setText(f"Loading {self._month_name} {self._year} events from seasky.org...")
        self.browser.setHtml("<p style='text-align:center; padding-top:40px;'>Fetching astronomical calendar...</p>")
        self._worker = _FetchWorker(self._month_name, parent=self)
        self._worker.loaded.connect(self._on_loaded)
        self._worker.start()

    def _on_loaded(self, events: list, source: str):
        self.refresh_btn.setEnabled(True)
        title_col = "#FBB03B" if self.dark else "#D64B82"
        date_col = "#40E0D0" if self.dark else "#0F766E"
        text_col = "#E6EDF3" if self.dark else "#1E293B"
        card_bg = "#141A24" if self.dark else "#F8FAFC"
        border_col = "#2A3548" if self.dark else "#CBD5E1"

        if events:
            src_note = "Live from seasky.org" if source == "live" else "Loaded from local cache (offline)"
            self.status_lbl.setText(f"{len(events)} astronomical events for {self._month_name} {self._year} • {src_note}")
            cards = []
            for ev in events:
                cards.append(
                    f"<div style='background:{card_bg}; border:1px solid {border_col}; "
                    f"border-radius:8px; padding:10px; margin-bottom:10px;'>"
                    f"<div style='color:{date_col}; font-weight:700; font-size:12px;'>{html_lib.escape(ev['date'])}</div>"
                    f"<div style='color:{title_col}; font-weight:700; font-size:14px; margin:2px 0 4px 0;'>"
                    f"{html_lib.escape(ev['title'])}</div>"
                    f"<div style='color:{text_col}; font-size:12px; line-height:1.45;'>"
                    f"{html_lib.escape(ev.get('description', ''))}</div>"
                    f"</div>"
                )
            self.browser.setHtml("<html><body>" + "".join(cards) + "</body></html>")
        else:
            self.status_lbl.setText("Unable to fetch live events right now.")
            self.browser.setHtml(
                f"<div style='padding:20px; color:{text_col}; text-align:center;'>"
                f"<p>Could not load events for <b>{self._month_name} {self._year}</b> from "
                f"<a href='{SEASKY_URL}'>seasky.org</a>.</p>"
                f"<p style='font-size:11px; color:#94A3B8;'>Details: {html_lib.escape(source)}</p>"
                f"<p>Check your internet connection and click <b>Refresh</b>.</p>"
                f"</div>"
            )
