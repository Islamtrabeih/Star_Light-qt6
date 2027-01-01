"""Fast cached CSV data loader and date utilities (100% Python stdlib, zero external deps)."""

from __future__ import annotations

import os
import re
from csv import reader
from datetime import datetime, timedelta

_CSV_CACHE: dict[tuple[str, float], list[list[str]]] = {}
_PARSED_DATE_CACHE: dict[tuple[str, float], tuple[list[datetime], list[list[str]]]] = {}

_COMMON_DATE_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%m-%d-%Y",
    "%d-%m-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%Y-%m",
)


def _detect_format(sample: str) -> str | None:
    s = sample.strip()
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        try:
            datetime.fromisoformat(s)
            return "__iso__"
        except ValueError:
            pass
    for fmt in _COMMON_DATE_FORMATS:
        try:
            datetime.strptime(s, fmt)
            return fmt
        except ValueError:
            continue
    return None


def _parse_single_date(raw: str, fmt: str | None) -> datetime | None:
    s = raw.strip()
    if not s or s.lower() in ("(blank)", "blank", "nan", "none", "null"):
        return None
    if fmt == "__iso__":
        try:
            return datetime.fromisoformat(s)
        except ValueError:
            pass
    elif fmt is not None:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass

    # Fallback: try ISO then all common formats
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        pass
    for candidate in _COMMON_DATE_FORMATS:
        try:
            return datetime.strptime(s, candidate)
        except ValueError:
            continue
    return None


class Data:
    def __init__(self, data_file: str):
        self.data_file = data_file

    def _cache_key(self) -> tuple[str, float]:
        abspath = os.path.abspath(self.data_file)
        mtime = os.path.getmtime(abspath)
        return (abspath, mtime)

    def loadfile(self) -> list[list[str]]:
        key = self._cache_key()
        cached = _CSV_CACHE.get(key)
        if cached is not None:
            return cached
        with open(self.data_file, "r", encoding="utf-8", errors="replace") as f:
            rows = list(reader(f))
        _CSV_CACHE[key] = rows
        return rows

    def _load_valid_rows(self) -> tuple[list[datetime], list[list[str]]]:
        """Return (parsed_dates, aligned_rows) skipping blank or unparseable rows."""
        key = self._cache_key()
        cached = _PARSED_DATE_CACHE.get(key)
        if cached is not None:
            return cached

        rows = self.loadfile()
        body = [r for r in rows[1:] if r and r[0].strip()]
        fmt = _detect_format(body[0][0]) if body else None

        dates: list[datetime] = []
        valid_rows: list[list[str]] = []
        for r in body:
            dt = _parse_single_date(r[0], fmt)
            if dt is not None:
                dates.append(dt)
                valid_rows.append(r)

        _PARSED_DATE_CACHE[key] = (dates, valid_rows)
        return dates, valid_rows

    def find(self, yy, mm, dd, i):
        try:
            target = datetime(int(yy), int(mm), int(dd))
        except ValueError:
            return False

        dates, valid_rows = self._load_valid_rows()
        try:
            row = dates.index(target)
        except ValueError:
            return False

        z = {"row_number": row + 2, "date": dates[: row + 1].copy()}
        data_slice = valid_rows[: row + 1]
        for j in range(1, i + 1):
            z[f"data{j}"] = [float(r[j]) for r in data_slice]
        return z

    def sort(self):
        dates, valid_rows = self._load_valid_rows()
        out_dates, out_vals = [], []
        for dt, r in zip(dates, valid_rows):
            try:
                val = float(r[1])
            except (ValueError, IndexError):
                continue
            out_dates.append(dt)
            out_vals.append(val)
        return {"date": out_dates, "data": out_vals}

    def multi_sort(self, i):
        dates, valid_rows = self._load_valid_rows()
        out_dates: list[datetime] = []
        cols: list[list[float]] = [[] for _ in range(i)]
        for dt, r in zip(dates, valid_rows):
            try:
                parsed = [float(r[j]) for j in range(1, i + 1)]
            except (ValueError, IndexError):
                continue
            out_dates.append(dt)
            for idx, val in enumerate(parsed):
                cols[idx].append(val)

        z = {"date": out_dates}
        for j in range(1, i + 1):
            z[f"data{j}"] = cols[j - 1]
        return z


def clear_data_cache():
    """Clear in-memory CSV and date caches."""
    _CSV_CACHE.clear()
    _PARSED_DATE_CACHE.clear()


class Date:
    def __init__(self, start: datetime):
        self.start = start

    def annual(self, delta: int, month: int = 1, day: int = 1) -> list[datetime]:
        last_year = self.start.year
        return [datetime(last_year + k + 1, month, day) for k in range(delta)]

    def monthly(self, delta: int, day: int = 1) -> list[datetime]:
        result = []
        last_year, last_month = self.start.year, self.start.month
        for _ in range(delta):
            if last_month == 12:
                last_year += 1
                last_month = 1
            else:
                last_month += 1
            result.append(datetime(last_year, last_month, day))
        return result

    def daily(self, delta: int) -> list[datetime]:
        return [self.start + timedelta(days=i) for i in range(1, delta + 1)]


class Extract:
    def __init__(self, text: str):
        self.text = text

    def nums(self) -> list[int]:
        return [int(i) for i in re.findall(r"[0-9]+", self.text)]
