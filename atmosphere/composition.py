"""Fast cached NRLMSISE-00 atmospheric composition time-series & vertical altitude profile generator."""

from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
import numpy as np

from methods.load import Data
from methods.msise.msise00 import gtd7
from methods.msise.msise00_class import ap_array, nrlmsise_flags, nrlmsise_input, nrlmsise_output

_START_ORDINAL = date(1957, 10, 1).toordinal()
_MONTH_DOY = (0, 1, 32, 61, 92, 122, 153, 183, 214, 245, 275, 306, 336)

# Physical constants for scale height H = R_gas * T / (M_bar * g)
R_GAS_J_MOL_K = 8.314462618
G0_M_S2 = 9.80665
RE_KM = 6378.137
# Molecular weights (g/mol) matching gtd7 out.d indices [He, O, N2, O2, Ar, total_rho, H, N, AnomO]
_SPECIES_MOL_WEIGHT = (4.0026, 15.999, 28.014, 31.998, 39.948, 0.0, 1.0079, 14.007, 15.999)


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
def _compute_all_properties(
    height: float, end_year: int, end_month: int, lat: float, lng: float, lst_hour: float = 12.0
):
    """Compute and cache all MSISe00 outputs once per (height, end_date, lat, lng, lst_hour)."""
    rows = Data("data/Index_Data.csv").loadfile()
    max_row = len(rows)

    flags = nrlmsise_flags()
    flags.switches[0] = 0
    for idx in range(1, 24):
        flags.switches[idx] = 1

    inp = nrlmsise_input()
    inp.alt = float(height)
    inp.g_lat = float(lat)
    inp.g_long = float(lng)
    inp.lst = float(lst_hour) % 24.0
    inp.sec = ((inp.lst - (float(lng) / 15.0)) % 24.0) * 3600.0

    aph = ap_array()
    out = nrlmsise_output()

    dates: list[datetime] = []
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


def compute_altitude_profile(
    year: int,
    month: int,
    lat: float = 0.0,
    lng: float = 0.0,
    lst_hour: float = 12.0,
    alt_min: float = 100.0,
    alt_max: float = 1000.0,
    n_pts: int = 91,
) -> dict:
    """Compute vertical NRLMSISE-00 profile (100–1000 km) including Noon vs Midnight diurnal bulge."""
    rows = Data("data/Index_Data.csv").loadfile()
    row_idx = (date(max(1965, int(year)), max(1, min(12, int(month))), 1).toordinal() - _START_ORDINAL) + 1
    row_idx = max(1, min(len(rows) - 1, row_idx))
    rd = rows[row_idx]
    f107a, f107, ap_val, ap_avg = float(rd[25]), float(rd[30]), float(rd[12]), float(rd[20])

    flags = nrlmsise_flags()
    flags.switches[0] = 0
    for idx in range(1, 24):
        flags.switches[idx] = 1
    aph = ap_array()
    for k in range(7):
        aph.a[k] = ap_avg

    alts = np.linspace(float(alt_min), float(alt_max), n_pts, dtype=np.float64)

    def _eval_at_lst(lst_h: float):
        inp = nrlmsise_input()
        inp.doy = _MONTH_DOY[max(1, min(12, int(month)))]
        inp.g_lat = float(lat)
        inp.g_long = float(lng)
        inp.lst = float(lst_h) % 24.0
        inp.sec = ((inp.lst - (float(lng) / 15.0)) % 24.0) * 3600.0
        inp.f107A = f107a
        inp.f107 = f107
        inp.ap = ap_val
        inp.ap_a = aph
        out = nrlmsise_output()

        rho, temp, scale_h, mean_m = [], [], [], []
        for h_km in alts:
            inp.alt = float(h_km)
            gtd7(inp, flags, out)
            rho_v = max(1e-30, float(out.d[5]))
            t_v = max(50.0, float(out.t[1]))
            # Mean molecular weight (g/mol) from species number densities
            num_sum = 0.0
            mass_sum = 0.0
            for idx_s in (0, 1, 2, 3, 4, 6, 7, 8):
                n_s = max(0.0, float(out.d[idx_s]))
                num_sum += n_s
                mass_sum += n_s * _SPECIES_MOL_WEIGHT[idx_s]
            m_bar = (mass_sum / num_sum) if num_sum > 0.0 else 16.0
            g_alt = G0_M_S2 * ((RE_KM / (RE_KM + float(h_km))) ** 2)
            # H (km) = R * T / ((M_bar * 1e-3 kg/mol) * g) / 1000 = R * T / (M_bar * g)
            h_scale_km = (R_GAS_J_MOL_K * t_v) / (m_bar * g_alt)
            rho.append(rho_v)
            temp.append(t_v)
            scale_h.append(h_scale_km)
            mean_m.append(m_bar)
        return (
            np.asarray(rho, dtype=np.float64),
            np.asarray(temp, dtype=np.float64),
            np.asarray(scale_h, dtype=np.float64),
            np.asarray(mean_m, dtype=np.float64),
        )

    rho_sel, temp_sel, sh_sel, mm_sel = _eval_at_lst(lst_hour)
    rho_noon, temp_noon, _, _ = _eval_at_lst(14.0)   # Thermospheric afternoon bulge (~14:00 LST)
    rho_night, temp_night, _, _ = _eval_at_lst(4.0)   # Pre-dawn minimum (~04:00 LST)

    idx_400 = int(np.argmin(np.abs(alts - 400.0)))
    bulge_ratio = float(rho_noon[idx_400] / max(rho_night[idx_400], 1e-30))
    summary = (
        f"=== NRLMSISE-00 Vertical Altitude Profile ({int(year)}-{int(month):02d}) ===\n"
        f"Location: Lat={lat:.1f}°, Lon={lng:.1f}° | LST={lst_hour:.1f} h | F10.7={f107:.1f} sfu | Ap={ap_val:.1f}\n"
        f"At 400 km (LST {lst_hour:.1f}h): ρ={rho_sel[idx_400]:.3e} g/cm³, T={temp_sel[idx_400]:.1f} K, "
        f"H={sh_sel[idx_400]:.1f} km, M̄={mm_sel[idx_400]:.2f} g/mol\n"
        f"Diurnal Bulge Ratio at 400 km (14:00 / 04:00 LST): {bulge_ratio:.2f}×\n"
        f"Exospheric Temp (1000 km): Day={temp_noon[-1]:.1f} K | Night={temp_night[-1]:.1f} K"
    )
    return {
        "altitudes": alts,
        "rho": rho_sel,
        "rho_day": rho_noon,
        "rho_night": rho_night,
        "temp": temp_sel,
        "temp_day": temp_noon,
        "temp_night": temp_night,
        "scale_height": sh_sel,
        "mean_mol_mass": mm_sel,
        "lst_hour": float(lst_hour),
        "f107": f107,
        "ap": ap_val,
        "summary": summary,
    }


def clear_composition_cache():
    """Clear the cached MSISe00 atmospheric composition table."""
    _compute_all_properties.cache_clear()


def composition(height, eler, elec, target_date, lat=0, lng=0, lst_hour=12.0):
    """Return (dates, values) for the requested MSISe00 property up to target_date."""
    end_y, end_m = int(target_date[0]), int(target_date[1])
    dates, channels = _compute_all_properties(
        float(height), end_y, end_m, float(lat), float(lng), float(lst_hour)
    )
    channel_idx = elec if eler == 0 else (9 + elec)
    return list(dates), list(channels[channel_idx])
