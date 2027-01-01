"""Fast cached NRLMSISE-00 atmospheric composition time-series generator."""

from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache

from methods.load import Data
from methods.msise.msise00 import gtd7
from methods.msise.msise00_class import ap_array, nrlmsise_flags, nrlmsise_input, nrlmsise_output

_START_ORDINAL = date(1957, 10, 1).toordinal()
_MONTH_DOY = (0, 1, 32, 61, 92, 122, 153, 183, 214, 245, 275, 306, 336)


def julian(year: int, month: int, day: int) -> float:
    """Julian date function taking [year, month, day]."""
    if month < 2:
        year -= 1
        month += 12
    if year > 1582 or (month <= 10 and day > 15):
        a = int(year / 100)
        b = 2 - a + int(a / 4)
    else:
        b = 0
    c = int((365.25 * year) - 0.75) if year < 0 else int(365.25 * year)
    d = int(30.6001 * (month + 1))
    return b + c + d + day + 1720994.5


def doy(year: int, month: int, day: int) -> int:
    k = 1 if year % 4 == 0 else 2
    return int((275 * month) / 9.0) - k * int((month + 9) / 12.0) + day - 30


@lru_cache(maxsize=64)
def _compute_all_properties(height: float, end_year: int, end_month: int, lat: float, lng: float):
    """Compute and cache all MSISe00 outputs once per (height, end_date, lat, lng).

    Because gtd7 returns all 9 species densities and 2 temperatures in one call,
    caching the full output makes switching properties at the same altitude instant.
    """
    rows = Data("data/Index_Data.csv").loadfile()
    max_row = len(rows)

    flags = nrlmsise_flags()
    flags.switches[0] = 0
    for idx in range(1, 24):
        flags.switches[idx] = 1

    inp = nrlmsise_input()
    inp.sec = 0.0
    inp.alt = float(height)
    inp.g_lat = float(lat)
    inp.g_long = float(lng)
    inp.lst = 0.0

    aph = ap_array()
    out = nrlmsise_output()

    dates: list[datetime] = []
    # Store 11 channels: 0..8 = d[0..8], 9 = t[0], 10 = t[1]
    channels: list[list[float]] = [[] for _ in range(11)]

    stop = False
    for y in range(1965, end_year + 1):
        for m in range(1, 13):
            row_idx = (date(y, m, 1).toordinal() - _START_ORDINAL) + 1
            if row_idx >= max_row:
                stop = True
                break
            rd = rows[row_idx]
            ap_avg = float(rd[20])
            for k in range(7):
                aph.a[k] = ap_avg

            inp.doy = _MONTH_DOY[m]
            inp.f107A = float(rd[25])
            inp.f107 = float(rd[30])
            inp.ap = float(rd[12])
            inp.ap_a = aph

            gtd7(inp, flags, out)

            dates.append(datetime(y, m, 1))
            for ch in range(9):
                channels[ch].append(out.d[ch])
            channels[9].append(out.t[0])
            channels[10].append(out.t[1])

            if y == end_year and m == end_month:
                stop = True
                break
        if stop:
            break

    return tuple(dates), tuple(tuple(ch) for ch in channels)


def clear_composition_cache():
    """Clear the cached MSISe00 atmospheric composition table."""
    _compute_all_properties.cache_clear()


def composition(height, eler, elec, target_date, lat=0, lng=0):
    """Return (dates, values) for the requested MSISe00 property up to target_date.

    eler=0 -> densities [He, O, N2, O2, Ar, density, H, N, Anoml] (elec 0..8)
    eler=1 -> temperatures [T_exosphere_K, T_K] (elec 0..1)
    """
    end_y, end_m = int(target_date[0]), int(target_date[1])
    dates, channels = _compute_all_properties(float(height), end_y, end_m, float(lat), float(lng))
    channel_idx = elec if eler == 0 else (9 + elec)
    return list(dates), list(channels[channel_idx])
