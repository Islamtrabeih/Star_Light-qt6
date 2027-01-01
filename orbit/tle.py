"""Two-Line Element (TLE) parser, pure-NumPy SGP4-enhanced propagator (B* drag + J2/J4 + Brouwer
short-period + WGS-84 geodetic), CelesTrak live TLE fetcher, and Ground-Station Pass Predictor.
"""

from __future__ import annotations

import datetime
import math
import urllib.request
import numpy as np

from methods.constants import J2, Re, mu
from orbit.orbit import Orbit

WGS84_A = 6378.137
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)
J4 = -1.61962159e-6
OMEGA_EARTH = 7.2921150e-5  # rad/s
C_LIGHT_KM_S = 299792.458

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


def _parse_tle_exp(field: str) -> float:
    """Parse TLE implicit-decimal scientific notation field like ' 17645-3' -> 0.17645e-3."""
    s = field.strip()
    if not s:
        return 0.0
    sign = -1.0 if s[0] == "-" else 1.0
    if s[0] in "+-":
        s = s[1:]
    # Find exponent sign inside remaining string
    for idx in range(len(s) - 1, 0, -1):
        if s[idx] in "+-":
            mant = s[:idx].strip()
            exp = int(s[idx:])
            if not mant:
                return 0.0
            return sign * float("0." + mant) * (10.0 ** exp)
    try:
        return sign * float(s)
    except ValueError:
        return 0.0


def gmst_rad(unix_ts: float | np.ndarray) -> np.ndarray | float:
    """Compute Greenwich Mean Sidereal Time (radians) from UNIX timestamp(s) (IAU 1982)."""
    scalar = np.ndim(unix_ts) == 0
    ts = np.atleast_1d(np.asarray(unix_ts, dtype=np.float64))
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
    """Parse standard NORAD 2-Line Elements (including n_dot & B* drag) into orbital parameters."""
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

    ndot_rev_day2 = 0.0
    if len(l1) >= 43:
        try:
            ndot_rev_day2 = float(l1[33:43].strip())
        except ValueError:
            ndot_rev_day2 = 0.0
    bstar = _parse_tle_exp(l1[53:61]) if len(l1) >= 61 else 0.0

    incl_deg = float(l2[8:16])
    raan_deg = float(l2[17:25])
    ecc = float("0." + l2[26:33].strip())
    argp_deg = float(l2[34:42])
    m0_deg = float(l2[43:51])
    mean_motion_rev_day = float(l2[52:63])

    # Recover Brouwer mean semi-major axis (SGP4 Kozai -> Brouwer conversion)
    n0 = 2.0 * math.pi * mean_motion_rev_day / 86400.0
    a1 = (mu / (n0 * n0)) ** (1.0 / 3.0)
    cos_i = math.cos(math.radians(incl_deg))
    theta2 = cos_i * cos_i
    x3thm1 = 3.0 * theta2 - 1.0
    beta02 = max(1e-12, 1.0 - ecc * ecc)
    beta0 = math.sqrt(beta02)
    del1 = 0.75 * J2 * ((WGS84_A / a1) ** 2) * (x3thm1 / (beta0 ** 3))
    a0 = a1 * (1.0 - (1.0 / 3.0) * del1 - del1 * del1 - (134.0 / 81.0) * (del1 ** 3))
    del0 = 0.75 * J2 * ((WGS84_A / a0) ** 2) * (x3thm1 / (beta0 ** 3))
    n_brouwer = n0 / (1.0 + del0)
    a_brouwer = a0 / (1.0 - del0)
    period_s = 2.0 * math.pi / n_brouwer

    return {
        "norad_id": norad_id,
        "a": a_brouwer,
        "e": ecc,
        "incl": incl_deg,
        "raan": raan_deg,
        "argp": argp_deg,
        "m0": m0_deg,
        "mean_motion": mean_motion_rev_day,
        "n_rad_s": n_brouwer,
        "ndot": ndot_rev_day2,
        "bstar": bstar,
        "period": period_s,
        "epoch_ts": epoch_ts,
        "epoch_dt": epoch_dt,
    }


def fetch_celestrak_tle(norad_id: str | int, timeout: float = 8.0) -> tuple[str, str, str]:
    """Fetch fresh 2-line NORAD TLE from CelesTrak GP API (returns (name, line1, line2))."""
    catnr = "".join(ch for ch in str(norad_id).strip() if ch.isdigit())
    if not catnr:
        raise ValueError("Provide a valid numeric NORAD Catalog ID (e.g., 25544 for ISS).")
    url = f"https://celestrak.org/NORAD/elements/gp.php?CATNR={catnr}&FORMAT=TLE"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Star-Light/2.0 (Astrodynamics Desktop Suite)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    l1 = next((ln for ln in lines if ln.startswith("1 ")), None)
    l2 = next((ln for ln in lines if ln.startswith("2 ")), None)
    if l1 is None or l2 is None:
        raise RuntimeError(f"CelesTrak did not return a valid TLE for NORAD #{catnr}.")
    name = lines[0] if not lines[0].startswith("1 ") else f"NORAD #{catnr}"
    return name, l1, l2


def _ecef_to_geodetic_vec(x: np.ndarray, y: np.ndarray, z: np.ndarray):
    """Vectorized WGS-84 ECEF (km) -> geodetic (lat_deg, lon_deg, alt_km)."""
    lon = np.arctan2(y, x)
    p = np.hypot(x, y)
    lat = np.arctan2(z, np.maximum(p, 1e-12) * (1.0 - WGS84_E2))
    for _ in range(4):
        sin_l = np.sin(lat)
        N = WGS84_A / np.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
        lat = np.arctan2(z + WGS84_E2 * N * sin_l, np.maximum(p, 1e-12))
    sin_l = np.sin(lat)
    cos_l = np.cos(lat)
    N = WGS84_A / np.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
    alt = np.where(
        np.abs(cos_l) > 1e-5,
        p / np.where(np.abs(cos_l) > 1e-5, cos_l, 1.0) - N,
        np.abs(z) / np.maximum(np.abs(sin_l), 1e-5) - N * (1.0 - WGS84_E2),
    )
    return np.degrees(lat), np.degrees(lon), alt


def propagate_tle_ecef(tle: dict, unix_times: np.ndarray) -> dict:
    """SGP4-enhanced TLE propagator: Brouwer elements + B* drag + J2/J4 secular + short-period + WGS-84."""
    times_abs = np.atleast_1d(np.asarray(unix_times, dtype=np.float64))
    t_rel = times_abs - float(tle["epoch_ts"])
    t_days = t_rel / 86400.0

    a0 = float(tle["a"])
    e0 = float(tle["e"])
    incl = math.radians(float(tle["incl"]))
    raan0 = math.radians(float(tle["raan"]))
    argp0 = math.radians(float(tle["argp"]))
    m0 = math.radians(float(tle["m0"]))
    ndot = float(tle.get("ndot", 0.0))
    bstar = float(tle.get("bstar", 0.0))

    n0 = float(tle.get("n_rad_s", math.sqrt(mu / (a0 ** 3))))
    period = 2.0 * math.pi / n0

    # Secular J2 + J4 rates (rad/s)
    cos_i = math.cos(incl)
    sin_i = math.sin(incl)
    sin2_i = sin_i * sin_i
    beta02 = max(1e-12, 1.0 - e0 * e0)
    p_latus = a0 * beta02
    re_p = WGS84_A / p_latus

    raan_dot = -1.5 * n0 * J2 * (re_p ** 2) * cos_i + (15.0 / 16.0) * n0 * J4 * (re_p ** 4) * cos_i * (
        1.0 + 1.5 * e0 * e0
    ) * (7.0 * sin2_i - 4.0)
    argp_dot = 0.75 * n0 * J2 * (re_p ** 2) * (5.0 * cos_i * cos_i - 1.0) - (15.0 / 32.0) * n0 * J4 * (
        re_p ** 4
    ) * (12.0 - 103.0 * sin2_i + 107.5 * sin2_i * sin2_i)
    m_dot = n0 + 0.75 * n0 * J2 * (re_p ** 2) * math.sqrt(beta02) * (3.0 * cos_i * cos_i - 1.0)

    # SGP4-style secular drag evolution (mean motion & semi-major axis drift from ndot / B*)
    # Limit drag drift cleanly for very old preset TLEs (>60 days) so visualization remains physical
    t_drag_days = np.clip(t_days, -60.0, 60.0)
    dn_rev_day = 2.0 * ndot * t_drag_days
    n_t = np.maximum(0.5 * n0, n0 + (2.0 * math.pi / 86400.0) * dn_rev_day)
    a_t = np.maximum(WGS84_A + 120.0, (mu / (n_t * n_t)) ** (1.0 / 3.0))
    # Subtle eccentricity circularization from B* drag
    e_t = np.clip(e0 - 1.5e-4 * abs(bstar) * t_drag_days, 1e-6, 0.99)

    M = (m0 + m_dot * t_rel + 0.5 * (2.0 * math.pi / (86400.0 ** 2)) * (2.0 * ndot) * (t_rel ** 2)) % (2.0 * np.pi)
    # Solve Kepler's equation per point (using scalar e0 for fast vectorized convergence, refined by e_t)
    E = Orbit.kepler_E_vec(e0, M)
    # 1 Newton step with e_t
    E = E - (E - e_t * np.sin(E) - M) / np.maximum(1e-9, 1.0 - e_t * np.cos(E))

    cosE = np.cos(E)
    sinE = np.sin(E)
    one_m_ecosE = 1.0 - e_t * cosE
    sqrt_1me2 = np.sqrt(np.maximum(1e-12, 1.0 - e_t * e_t))

    cos_f = (cosE - e_t) / one_m_ecosE
    sin_f = (sqrt_1me2 * sinE) / one_m_ecosE
    r_k = a_t * one_m_ecosE

    raan = raan0 + raan_dot * t_rel
    argp = argp0 + argp_dot * t_rel
    u = argp + np.arctan2(sin_f, cos_f)

    # Brouwer/SGP4 short-period J2 corrections in radius r, argument of latitude u, and inclination i
    p_t = a_t * (1.0 - e_t * e_t)
    j2_sp = 0.25 * J2 * ((WGS84_A / p_t) ** 2)
    cos_2u = np.cos(2.0 * u)
    sin_2u = np.sin(2.0 * u)
    r_mag = r_k * (1.0 - 1.5 * j2_sp * sin2_i * cos_2u)
    u_corr = u - 0.5 * j2_sp * (7.0 * cos_i * cos_i - 1.0) * sin_2u
    inc_corr = incl + 1.5 * j2_sp * sin_i * cos_i * cos_2u
    raan_corr = raan + 1.5 * j2_sp * cos_i * sin_2u

    cO, sO = np.cos(raan_corr), np.sin(raan_corr)
    cu, su = np.cos(u_corr), np.sin(u_corr)
    ci, si = np.cos(inc_corr), np.sin(inc_corr)

    # ECI position from corrected (r, u, i, raan)
    x_eci = r_mag * (cO * cu - sO * su * ci)
    y_eci = r_mag * (sO * cu + cO * su * ci)
    z_eci = r_mag * (su * si)

    # ECI -> ECEF via exact GMST(t)
    theta = gmst_rad(times_abs)
    ct, st = np.cos(theta), np.sin(theta)
    x_ecef = ct * x_eci + st * y_eci
    y_ecef = -st * x_eci + ct * y_eci
    z_ecef = z_eci

    ecef = np.column_stack((x_ecef, y_ecef, z_ecef))
    lat, lon, alt = _ecef_to_geodetic_vec(x_ecef, y_ecef, z_ecef)
    r_norm = np.linalg.norm(ecef, axis=1)
    speed = np.sqrt(np.maximum(0.0, mu * (2.0 / np.maximum(r_norm, 1e-9) - 1.0 / a_t)))

    return {
        "ecef": ecef,
        "lat": lat,
        "lon": lon,
        "alt": alt,
        "speed": speed,
        "period": period,
    }


def observer_ecef(lat_deg: float, lon_deg: float, alt_m: float = 0.0) -> np.ndarray:
    """Convert observer WGS-84 geodetic (lat_deg, lon_deg, alt_m) to ECEF (km)."""
    lat = math.radians(float(lat_deg))
    lon = math.radians(float(lon_deg))
    h_km = float(alt_m) / 1000.0
    sin_l, cos_l = math.sin(lat), math.cos(lat)
    N = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
    return np.array(
        [
            (N + h_km) * cos_l * math.cos(lon),
            (N + h_km) * cos_l * math.sin(lon),
            (N * (1.0 - WGS84_E2) + h_km) * sin_l,
        ],
        dtype=np.float64,
    )


def observer_look_angles(
    sat_ecef: np.ndarray, obs_lat_deg: float, obs_lon_deg: float, obs_alt_m: float = 0.0
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute topocentric (azimuth_deg, elevation_deg, slant_range_km) from observer to sat_ecef (N, 3)."""
    obs = observer_ecef(obs_lat_deg, obs_lon_deg, obs_alt_m)
    rho = np.atleast_2d(sat_ecef) - obs[None, :]

    lat = math.radians(float(obs_lat_deg))
    lon = math.radians(float(obs_lon_deg))
    sl, cl = math.sin(lat), math.cos(lat)
    so, co = math.sin(lon), math.cos(lon)

    # Topocentric South-East-Zenith (SEZ) frame
    s_comp = sl * co * rho[:, 0] + sl * so * rho[:, 1] - cl * rho[:, 2]
    e_comp = -so * rho[:, 0] + co * rho[:, 1]
    z_comp = cl * co * rho[:, 0] + cl * so * rho[:, 1] + sl * rho[:, 2]

    rng = np.maximum(1e-9, np.sqrt(s_comp * s_comp + e_comp * e_comp + z_comp * z_comp))
    el_deg = np.degrees(np.arcsin(np.clip(z_comp / rng, -1.0, 1.0)))
    az_deg = (np.degrees(np.arctan2(e_comp, -s_comp)) + 360.0) % 360.0
    return az_deg, el_deg, rng


def predict_ground_passes(
    tle: dict,
    obs_lat_deg: float,
    obs_lon_deg: float,
    obs_alt_m: float = 0.0,
    start_ts: float | None = None,
    hours: float = 24.0,
    min_el_deg: float = 10.0,
    step_s: float = 20.0,
) -> list[dict]:
    """Predict visible overhead satellite passes (AOS, Max-El, LOS, Doppler, skyplot track)."""
    t0 = float(start_ts) if start_ts is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
    n_pts = max(60, int((hours * 3600.0) / step_s))
    times = t0 + np.arange(n_pts, dtype=np.float64) * step_s
    res = propagate_tle_ecef(tle, times)
    az, el, rng = observer_look_angles(res["ecef"], obs_lat_deg, obs_lon_deg, obs_alt_m)

    above = el >= 0.0
    passes: list[dict] = []
    i = 0
    while i < n_pts:
        if not above[i]:
            i += 1
            continue
        j = i
        while j < n_pts and above[j]:
            j += 1
        seg_el = el[i:j]
        peak_rel = int(np.argmax(seg_el))
        max_el = float(seg_el[peak_rel])
        if max_el >= float(min_el_deg):
            seg_t = times[i:j]
            seg_az = az[i:j]
            seg_rng = rng[i:j]
            # Range rate (km/s) & Doppler shift at 145.8 MHz (VHF) and 437.8 MHz (UHF)
            rng_rate = np.gradient(seg_rng, step_s) if len(seg_rng) > 1 else np.zeros_like(seg_rng)
            max_doppler_uhf_khz = float(np.max(np.abs(-437800.0 * rng_rate / C_LIGHT_KM_S)))
            passes.append(
                {
                    "aos_ts": float(seg_t[0]),
                    "tca_ts": float(seg_t[peak_rel]),
                    "los_ts": float(seg_t[-1]),
                    "duration_s": float(seg_t[-1] - seg_t[0]),
                    "max_el_deg": max_el,
                    "aos_az_deg": float(seg_az[0]),
                    "tca_az_deg": float(seg_az[peak_rel]),
                    "los_az_deg": float(seg_az[-1]),
                    "min_range_km": float(seg_rng[peak_rel]),
                    "peak_doppler_uhf_khz": max_doppler_uhf_khz,
                    "az_track": seg_az,
                    "el_track": seg_el,
                    "t_track": seg_t,
                }
            )
        i = j
    return passes


def latlon_alt_to_ecef(lon_deg, lat_deg, alt_km=400.0) -> np.ndarray:
    """Convert WGS-84 geodetic (lon_deg, lat_deg, alt_km) to ECEF (N, 3) km."""
    lon = np.radians(np.asarray(lon_deg, dtype=np.float64))
    lat = np.radians(np.asarray(lat_deg, dtype=np.float64))
    alt = np.asarray(alt_km, dtype=np.float64)
    sin_l, cos_l = np.sin(lat), np.cos(lat)
    N = WGS84_A / np.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
    return np.column_stack(
        (
            (N + alt) * cos_l * np.cos(lon),
            (N + alt) * cos_l * np.sin(lon),
            (N * (1.0 - WGS84_E2) + alt) * sin_l,
        )
    )
