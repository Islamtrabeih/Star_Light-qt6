"""Two-Line Element (TLE) parser and real-time J2/GMST orbital propagator (pure NumPy)."""

from __future__ import annotations

import datetime
import math
import numpy as np

from methods.constants import J2, Re, mu
from orbit.orbit import Orbit

OMEGA_EARTH = 7.2921150e-5  # rad/s

# Real-format NORAD Two-Line Element (TLE) presets
TLE_PRESETS: dict[str, tuple[str, str]] = {
    "ISS (ZARYA)": (
        "1 25544U 98067A   25229.18034946  .00009619  00000-0  17645-3 0  9996",
        "2 25544  51.6356   4.7550 0003499 229.5075 130.5609 15.49975761524621",
    ),
    "Hubble (HST)": (
        "1 20580U 90037B   25229.12045120  .00001820  00000-0  82341-4 0  9991",
        "2 20580  28.4694 112.4521 0002815  84.2150 275.9102 15.09281421912345",
    ),
    "NOAA-19 (Sun-Sync)": (
        "1 33591U 09005A   25229.15210000  .00000112  00000-0  84512-4 0  9992",
        "2 33591  98.7124 195.2104 0014125  68.1200 292.1450 14.12495120845120",
    ),
    "Sentinel-2A": (
        "1 40697U 15028A   25229.10450000  .00000045  00000-0  21450-4 0  9997",
        "2 40697  98.5685  18.4210 0001182  90.1240 270.0110 14.30818200531240",
    ),
    "GPS BIIR-2 (MEO)": (
        "1 24876U 97035A   25229.00000000 -.00000032  00000-0  00000-0 0  9994",
        "2 24876  55.4120 141.2500 0051200  22.4100 337.8200  2.00563210204120",
    ),
    "Molniya-3 (HEO)": (
        "1 27922U 03037A   25229.05000000  .00000080  00000-0  10000-3 0  9993",
        "2 27922  63.4120  92.5000 7215000 270.1200  28.4500  2.00612400158420",
    ),
    "Geostationary (GEO)": (
        "1 41866U 16071A   25229.00000000 -.00000210  00000-0  00000-0 0  9995",
        "2 41866   0.0450  75.2000 0001800 120.5000 240.1000  1.00270120 31802",
    ),
}


def gmst_rad(unix_ts: float | np.ndarray) -> np.ndarray | float:
    """Compute Greenwich Mean Sidereal Time (radians) from UNIX timestamp(s) (IAU 1982)."""
    scalar = np.ndim(unix_ts) == 0
    ts = np.atleast_1d(np.asarray(unix_ts, dtype=np.float64))
    # Julian Date directly from UNIX timestamp: 1970-01-01T00:00:00Z = JD 2440587.5
    jd = 2440587.5 + ts / 86400.0
    T = (jd - 2451545.0) / 36525.0
    gmst_sec = (
        67310.54841
        + (876600.0 * 3600.0 + 8640184.812866) * T
        + 0.093104 * (T ** 2)
        - 6.2e-6 * (T ** 3)
    )
    gmst_deg = (gmst_sec / 240.0) % 360.0
    rad = np.radians(gmst_deg)
    return float(rad[0]) if scalar else rad


def parse_tle(line1: str, line2: str) -> dict:
    """Parse standard NORAD 2-Line Elements into Keplerian elements & epoch timestamp."""
    l1 = line1.strip()
    l2 = line2.strip()
    if len(l1) < 32 or len(l2) < 63:
        raise ValueError("Invalid TLE format: Line 1 must be >= 32 chars and Line 2 >= 63 chars.")
    if not l1.startswith("1 ") or not l2.startswith("2 "):
        raise ValueError("Invalid TLE format: Line 1 must start with '1 ' and Line 2 with '2 '.")

    norad_id = l1[2:7].strip()
    epoch_str = l1[18:32].strip()
    yy = int(epoch_str[:2])
    day_of_year = float(epoch_str[2:])
    year = 2000 + yy if yy < 57 else 1900 + yy
    jan1 = datetime.datetime(year, 1, 1, tzinfo=datetime.timezone.utc)
    epoch_dt = jan1 + datetime.timedelta(days=day_of_year - 1.0)
    epoch_ts = epoch_dt.timestamp()

    incl_deg = float(l2[8:16])
    raan_deg = float(l2[17:25])
    ecc = float("0." + l2[26:33].strip())
    argp_deg = float(l2[34:42])
    m0_deg = float(l2[43:51])
    mean_motion_rev_day = float(l2[52:63])

    n_rad_s = 2.0 * math.pi * mean_motion_rev_day / 86400.0
    a_km = (mu ** (1.0 / 3.0)) / (n_rad_s ** (2.0 / 3.0))
    period_s = 86400.0 / mean_motion_rev_day

    return {
        "norad_id": norad_id,
        "a": a_km,
        "e": ecc,
        "incl": incl_deg,
        "raan": raan_deg,
        "argp": argp_deg,
        "m0": m0_deg,
        "mean_motion": mean_motion_rev_day,
        "period": period_s,
        "epoch_ts": epoch_ts,
        "epoch_dt": epoch_dt,
    }


def propagate_tle_ecef(tle: dict, unix_times: np.ndarray) -> dict:
    """Propagate TLE elements with J2 secular precession + exact GMST Earth rotation.

    Parameters
    ----------
    tle : dict
        Output of `parse_tle()` (or dict with keys a, e, incl, raan, argp, m0, epoch_ts).
    unix_times : np.ndarray
        Array of absolute UNIX timestamps (UTC seconds).

    Returns
    -------
    dict with keys: ecef (Nx3 km), lat (deg), lon (deg), alt (km), speed (km/s), period (s)
    """
    times_abs = np.atleast_1d(np.asarray(unix_times, dtype=np.float64))
    t_rel = times_abs - float(tle["epoch_ts"])

    a = float(tle["a"])
    e = float(tle["e"])
    incl = math.radians(float(tle["incl"]))
    raan0 = math.radians(float(tle["raan"]))
    argp0 = math.radians(float(tle["argp"]))
    m0 = math.radians(float(tle["m0"]))

    n = math.sqrt(mu / (a ** 3))
    period = 2.0 * math.pi / n

    # Secular J2 rates (rad/s)
    p_latus = a * max(1e-12, 1.0 - e * e)
    j2_fac = -1.5 * n * J2 * ((Re / p_latus) ** 2)
    raan_dot = j2_fac * math.cos(incl)
    argp_dot = -0.5 * j2_fac * (5.0 * (math.cos(incl) ** 2) - 1.0)
    # Perturbed mean anomaly rate
    m_dot = n + 0.75 * n * J2 * ((Re / p_latus) ** 2) * math.sqrt(max(1e-12, 1.0 - e * e)) * (
        3.0 * (math.cos(incl) ** 2) - 1.0
    )

    M = (m0 + m_dot * t_rel) % (2.0 * np.pi)
    E = Orbit.kepler_E_vec(e, M)

    cosE = np.cos(E)
    sinE = np.sin(E)
    one_m_ecosE = 1.0 - e * cosE
    sqrt_1me2 = math.sqrt(max(1e-12, 1.0 - e * e))

    cos_f = (cosE - e) / one_m_ecosE
    sin_f = (sqrt_1me2 * sinE) / one_m_ecosE
    r_mag = a * one_m_ecosE

    rx_pf = r_mag * cos_f
    ry_pf = r_mag * sin_f

    raan = raan0 + raan_dot * t_rel
    argp = argp0 + argp_dot * t_rel
    cO, sO = np.cos(raan), np.sin(raan)
    cw, sw = np.cos(argp), np.sin(argp)
    ci, si = math.cos(incl), math.sin(incl)

    # Perifocal -> ECI (standard Rz(raan) @ Rx(incl) @ Rz(argp))
    q11 = cO * cw - sO * sw * ci
    q12 = -cO * sw - sO * cw * ci
    q21 = sO * cw + cO * sw * ci
    q22 = -sO * sw + cO * cw * ci
    q31 = sw * si
    q32 = cw * si

    x_eci = q11 * rx_pf + q12 * ry_pf
    y_eci = q21 * rx_pf + q22 * ry_pf
    z_eci = q31 * rx_pf + q32 * ry_pf

    # ECI -> ECEF via exact GMST(t)
    theta = gmst_rad(times_abs)
    ct, st = np.cos(theta), np.sin(theta)
    x_ecef = ct * x_eci + st * y_eci
    y_ecef = -st * x_eci + ct * y_eci
    z_ecef = z_eci

    ecef = np.column_stack((x_ecef, y_ecef, z_ecef))
    r_norm = np.linalg.norm(ecef, axis=1)
    lat = np.degrees(np.arcsin(np.clip(z_ecef / np.maximum(r_norm, 1e-9), -1.0, 1.0)))
    lon = np.degrees(np.arctan2(y_ecef, x_ecef))
    alt = r_norm - Re
    speed = np.sqrt(np.maximum(0.0, mu * (2.0 / np.maximum(r_norm, 1e-9) - 1.0 / a)))

    return {
        "ecef": ecef,
        "lat": lat,
        "lon": lon,
        "alt": alt,
        "speed": speed,
        "period": period,
    }


def latlon_alt_to_ecef(lon_deg, lat_deg, alt_km=400.0) -> np.ndarray:
    """Convert (lon_deg, lat_deg, alt_km) to ECEF (N, 3) km."""
    lon = np.radians(np.asarray(lon_deg, dtype=np.float64))
    lat = np.radians(np.asarray(lat_deg, dtype=np.float64))
    r = Re + np.asarray(alt_km, dtype=np.float64)
    cos_lat = np.cos(lat)
    return np.column_stack((r * cos_lat * np.cos(lon), r * cos_lat * np.sin(lon), r * np.sin(lat)))
