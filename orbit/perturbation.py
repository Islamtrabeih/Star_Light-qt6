"""High-fidelity orbital perturbations (pure NumPy):
- WGS-84 ellipsoidal geodetic coordinates (eliminating 21.4 km spherical-Earth polar error)
- Earth Zonal Harmonics J2–J6 (WGS-84 / EGM96) + analytical secular rates
- Dynamic NRLMSISE-00 atmospheric drag coupling (F10.7, Ap, diurnal LST & latitude)
- Solar Radiation Pressure (SRP) with conical Earth umbra/penumbra shadow model
- Lunisolar (Sun + Moon) 3rd-body gravitational perturbations
- Adaptive Dormand–Prince RK4(5) numerical integrator
"""

from __future__ import annotations

import datetime
import math
import numpy as np

from methods.constants import Re, mu
from methods.msise.msise00 import gtd7
from methods.msise.msise00_class import ap_array, nrlmsise_flags, nrlmsise_input, nrlmsise_output
from orbit.lifetime import Atmosphere
from orbit.orbit import Orbit

# Earth WGS-84 / EGM96 constants
WGS84_A = 6378.137
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)
OMEGA_EARTH = 7.2921150e-5  # rad/s

# Zonal harmonic coefficients
J2 = 1.08262668e-3
J3 = -2.53265648e-6
J4 = -1.61962159e-6
J5 = -2.27296082e-7
J6 = 5.40681239e-7

# Third-body & SRP constants
MU_SUN = 1.32712440018e11   # km^3/s^2
MU_MOON = 4902.800066       # km^3/s^2
AU_KM = 149597870.7         # km
R_SUN_KM = 696340.0         # km
P_SOLAR_1AU = 4.56e-6       # N/m^2 (solar radiation pressure at 1 AU)

ZONAL_PRESETS = {
    "J2 Only": 2,
    "J2 + J3": 3,
    "J2 + J3 + J4": 4,
    "Full J2–J6": 6,
}


# ---------------------------------------------------------------------------
# WGS-84 Ellipsoidal Geodetic Coordinates & GMST
# ---------------------------------------------------------------------------
def _datetime_to_jd(dt_utc: datetime.datetime) -> float:
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=datetime.timezone.utc)
    return 2440587.5 + dt_utc.timestamp() / 86400.0


def _gmst_rad_from_jd(jd: float) -> float:
    T = (jd - 2451545.0) / 36525.0
    gmst_sec = (
        67310.54841
        + (876600.0 * 3600.0 + 8640184.812866) * T
        + 0.093104 * (T ** 2)
        - 6.2e-6 * (T ** 3)
    )
    return math.radians((gmst_sec / 240.0) % 360.0)


def ecef_to_geodetic_wgs84(r_ecef: np.ndarray) -> tuple[float, float, float]:
    """Convert ECEF vector (km) to WGS-84 geodetic (lat_deg, lon_deg, alt_km)."""
    x, y, z = float(r_ecef[0]), float(r_ecef[1]), float(r_ecef[2])
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    if p < 1e-10:
        lat = math.copysign(math.pi / 2.0, z)
        alt = abs(z) - WGS84_A * math.sqrt(1.0 - WGS84_E2)
        return math.degrees(lat), math.degrees(lon), alt

    # Bowring / Newton-Raphson iteration (converges to <1 mm in 4 iterations)
    lat = math.atan2(z, p * (1.0 - WGS84_E2))
    for _ in range(5):
        sin_l = math.sin(lat)
        N = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
        lat_new = math.atan2(z + WGS84_E2 * N * sin_l, p)
        if abs(lat_new - lat) < 1e-11:
            lat = lat_new
            break
        lat = lat_new

    sin_l = math.sin(lat)
    cos_l = math.cos(lat)
    N = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_l * sin_l)
    alt = (p / cos_l - N) if abs(cos_l) > 1e-6 else (abs(z) / abs(sin_l) - N * (1.0 - WGS84_E2))
    return math.degrees(lat), math.degrees(lon), alt


def eci_to_geodetic_wgs84(r_eci: np.ndarray, jd: float) -> tuple[float, float, float]:
    """Convert ECI position (km) at Julian Date `jd` to WGS-84 (lat_deg, lon_deg, alt_km)."""
    gmst = _gmst_rad_from_jd(jd)
    cg, sg = math.cos(gmst), math.sin(gmst)
    x_ef = cg * float(r_eci[0]) + sg * float(r_eci[1])
    y_ef = -sg * float(r_eci[0]) + cg * float(r_eci[1])
    z_ef = float(r_eci[2])
    return ecef_to_geodetic_wgs84(np.array([x_ef, y_ef, z_ef], dtype=np.float64))


# ---------------------------------------------------------------------------
# Analytical Sun & Moon ECI Ephemerides (for SRP Eclipse & 3rd-Body Gravity)
# ---------------------------------------------------------------------------
def sun_position_eci(jd: float) -> np.ndarray:
    """Analytical geocentric Sun position vector in ECI (km), accuracy ~0.01 deg."""
    n = jd - 2451545.0
    L = math.radians((280.460 + 0.9856474 * n) % 360.0)
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    lam = L + math.radians(1.915 * math.sin(g) + 0.020 * math.sin(2.0 * g))
    eps = math.radians(23.439 - 3.6e-7 * n)
    r_au = 1.00014 - 0.01671 * math.cos(g) - 0.00014 * math.cos(2.0 * g)
    r_km = r_au * AU_KM
    return np.array(
        [
            r_km * math.cos(lam),
            r_km * math.cos(eps) * math.sin(lam),
            r_km * math.sin(eps) * math.sin(lam),
        ],
        dtype=np.float64,
    )


def moon_position_eci(jd: float) -> np.ndarray:
    """Analytical geocentric Moon position vector in ECI (km), accuracy ~0.3 deg."""
    T = (jd - 2451545.0) / 36525.0
    lam_deg = (
        218.31617 + 481267.88088 * T
        + 6.28875 * math.sin(math.radians(134.96292 + 477198.86753 * T))
        + 1.27402 * math.sin(math.radians(259.33588 - 413335.35540 * T))
        + 0.65831 * math.sin(math.radians(235.70000 + 890534.22000 * T))
        + 0.21362 * math.sin(math.radians(269.92584 + 954397.73506 * T))
    )
    beta_deg = (
        5.12819 * math.sin(math.radians(93.27283 + 483202.01873 * T))
        + 0.28060 * math.sin(math.radians(228.23575 + 960400.88626 * T))
    )
    pi_deg = (
        0.950724
        + 0.051818 * math.cos(math.radians(134.96292 + 477198.86753 * T))
        + 0.009531 * math.cos(math.radians(259.33588 - 413335.35540 * T))
        + 0.007843 * math.cos(math.radians(235.70000 + 890534.22000 * T))
    )
    r_km = WGS84_A / math.sin(math.radians(pi_deg))
    lam = math.radians(lam_deg)
    beta = math.radians(beta_deg)
    eps = math.radians(23.439291 - 0.0130042 * T)

    x_ecl = r_km * math.cos(beta) * math.cos(lam)
    y_ecl = r_km * math.cos(beta) * math.sin(lam)
    z_ecl = r_km * math.sin(beta)

    return np.array(
        [
            x_ecl,
            y_ecl * math.cos(eps) - z_ecl * math.sin(eps),
            y_ecl * math.sin(eps) + z_ecl * math.cos(eps),
        ],
        dtype=np.float64,
    )


# ---------------------------------------------------------------------------
# Perturbing Accelerations (Zonal J2-J6, Dynamic NRLMSISE-00 Drag, SRP, 3rd-Body)
# ---------------------------------------------------------------------------
def zonal_acceleration(r_vec: np.ndarray, max_j: int = 4) -> np.ndarray:
    """Exact 3D Cartesian perturbing acceleration (km/s^2) from Earth zonal harmonics J2..J6."""
    x, y, z = float(r_vec[0]), float(r_vec[1]), float(r_vec[2])
    r2 = x * x + y * y + z * z
    r = math.sqrt(r2)
    if r < 1e-6:
        return np.zeros(3, dtype=np.float64)

    inv_r = 1.0 / r
    z_r = z * inv_r
    z2 = z_r * z_r
    ax = ay = az = 0.0

    if max_j >= 2:
        c2 = -1.5 * J2 * mu * (Re ** 2) / (r ** 5)
        f2_xy = 1.0 - 5.0 * z2
        f2_z = 3.0 - 5.0 * z2
        ax += c2 * x * f2_xy
        ay += c2 * y * f2_xy
        az += c2 * z * f2_z

    if max_j >= 3:
        c3 = -2.5 * J3 * mu * (Re ** 3) / (r ** 7)
        f3_xy = 3.0 * z - 7.0 * z * z2
        ax += c3 * x * f3_xy
        ay += c3 * y * f3_xy
        az += c3 * (6.0 * z * z - 7.0 * z * z * z2 - 0.6 * r2)

    if max_j >= 4:
        c4 = (15.0 / 8.0) * J4 * mu * (Re ** 4) / (r ** 7)
        z4 = z2 * z2
        f4_xy = 1.0 - 14.0 * z2 + 21.0 * z4
        f4_z = 5.0 - (70.0 / 3.0) * z2 + 21.0 * z4
        ax += c4 * x * f4_xy
        ay += c4 * y * f4_xy
        az += c4 * z * f4_z

    if max_j >= 5:
        c5 = (3.0 / 8.0) * J5 * mu * (Re ** 5) / (r ** 9)
        z4 = z2 * z2
        f5_xy = 35.0 * z - 210.0 * z * z2 + 231.0 * z * z4
        ax += c5 * x * f5_xy
        ay += c5 * y * f5_xy
        az += c5 * (105.0 * z * z - 315.0 * z * z * z2 + 231.0 * z * z * z4 - 5.0 * r2)

    if max_j >= 6:
        c6 = -(1.0 / 16.0) * J6 * mu * (Re ** 6) / (r ** 9)
        z4 = z2 * z2
        z6 = z4 * z2
        f6_xy = 35.0 - 945.0 * z2 + 3465.0 * z4 - 3003.0 * z6
        f6_z = 245.0 - 2205.0 * z2 + 4851.0 * z4 - 3003.0 * z6
        ax += c6 * x * f6_xy
        ay += c6 * y * f6_xy
        az += c6 * z * f6_z

    return np.array([ax, ay, az], dtype=np.float64)


class _NRLMSISEDensityEvaluator:
    """Fast bucket-cached NRLMSISE-00 density evaluator (kg/m^3) for RK4/RK45 orbit drag."""

    def __init__(self, f107: float = 150.0, ap: float = 15.0):
        self.f107 = float(f107)
        self.ap = float(ap)
        self._flags = nrlmsise_flags()
        self._flags.switches[0] = 0
        for idx in range(1, 24):
            self._flags.switches[idx] = 1
        self._aph = ap_array()
        for k in range(7):
            self._aph.a[k] = self.ap
        self._inp = nrlmsise_input()
        self._inp.f107A = self.f107
        self._inp.f107 = self.f107
        self._inp.ap = self.ap
        self._inp.ap_a = self._aph
        self._out = nrlmsise_output()
        self._cache: dict[tuple[int, int, int, int], float] = {}

    def density_kg_m3(self, alt_km: float, lat_deg: float, lon_deg: float, jd: float) -> float:
        if alt_km > 1200.0:
            return 0.0
        alt_clamped = max(80.0, float(alt_km))
        # Derive day-of-year and UTC seconds from Julian Date
        unix_s = (jd - 2440587.5) * 86400.0
        dt_utc = datetime.datetime.fromtimestamp(unix_s, tz=datetime.timezone.utc)
        doy = dt_utc.timetuple().tm_yday
        sec = dt_utc.hour * 3600.0 + dt_utc.minute * 60.0 + dt_utc.second
        lst = ((sec / 3600.0) + (lon_deg / 15.0)) % 24.0

        # Quantize lookup bucket (0.5 km alt, 10° lat, 2 hr LST, 5-day DOY) for ~30x speedup
        key = (int(round(alt_clamped * 2.0)), int(round(lat_deg / 10.0)), int(round(lst / 2.0)), doy // 5)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        self._inp.doy = doy
        self._inp.sec = sec
        self._inp.alt = alt_clamped
        self._inp.g_lat = float(lat_deg)
        self._inp.g_long = float(lon_deg)
        self._inp.lst = lst
        gtd7(self._inp, self._flags, self._out)
        # gtd7 returns d[5] in g/cm^3 -> * 1000.0 = kg/m^3
        rho_kg_m3 = max(0.0, float(self._out.d[5]) * 1000.0)
        if len(self._cache) < 8192:
            self._cache[key] = rho_kg_m3
        return rho_kg_m3


def earth_shadow_factor(r_eci: np.ndarray, r_sun: np.ndarray) -> float:
    """Conical Earth shadow illumination factor nu in [0.0 (umbra), 1.0 (full sun)]."""
    s_vec = r_sun - r_eci
    s_mag = float(np.linalg.norm(s_vec))
    r_mag = float(np.linalg.norm(r_eci))
    if s_mag < 1e-6 or r_mag < 1e-6:
        return 1.0

    # Check if satellite is on night side relative to Earth
    if float(np.dot(r_eci, r_sun)) >= 0.0:
        return 1.0

    a_sun = math.asin(min(1.0, R_SUN_KM / s_mag))
    b_earth = math.asin(min(1.0, WGS84_A / r_mag))
    cos_c = float(np.clip(np.dot(-r_eci, s_vec) / (r_mag * s_mag), -1.0, 1.0))
    c_ang = math.acos(cos_c)

    if c_ang >= a_sun + b_earth:
        return 1.0  # Full sunlight
    if b_earth > a_sun and c_ang <= b_earth - a_sun:
        return 0.0  # Total umbra
    # Smooth linear penumbra transition
    denom = max(1e-9, 2.0 * a_sun)
    return float(np.clip((c_ang - abs(b_earth - a_sun)) / denom, 0.0, 1.0))


def srp_acceleration(
    r_eci: np.ndarray, r_sun: np.ndarray, cr: float = 1.4, area_m2: float = 1.0, mass_kg: float = 100.0
) -> np.ndarray:
    """Solar Radiation Pressure perturbing acceleration (km/s^2) with conical Earth shadow."""
    nu = earth_shadow_factor(r_eci, r_sun)
    if nu <= 0.0 or mass_kg <= 0.0 or area_m2 <= 0.0:
        return np.zeros(3, dtype=np.float64)
    sat_to_sun = r_sun - r_eci
    dist_km = float(np.linalg.norm(sat_to_sun))
    if dist_km < 1e-6:
        return np.zeros(3, dtype=np.float64)
    # Inverse-square solar flux scaling relative to 1 AU; convert m/s^2 -> km/s^2 (*1e-3)
    p_srp = P_SOLAR_1AU * ((AU_KM / dist_km) ** 2)
    accel_mag = nu * p_srp * float(cr) * (float(area_m2) / float(mass_kg)) * 1e-3
    return -accel_mag * (sat_to_sun / dist_km)


def third_body_acceleration(r_eci: np.ndarray, r_body: np.ndarray, mu_body: float) -> np.ndarray:
    """Third-body gravitational perturbation (km/s^2) using Battin's numerically stable form."""
    d_vec = r_body - r_eci
    d_mag = float(np.linalg.norm(d_vec))
    b_mag = float(np.linalg.norm(r_body))
    if d_mag < 1e-6 or b_mag < 1e-6:
        return np.zeros(3, dtype=np.float64)
    return mu_body * (d_vec / (d_mag ** 3) - r_body / (b_mag ** 3))


def zonal_secular_rates(a_km: float, e: float, incl_deg: float, max_j: int = 4) -> dict:
    """Compute analytical secular drift rates (deg/day) from J2 (+ J4 secular + J3 long-period)."""
    a = float(a_km)
    e = float(e)
    inc = math.radians(float(incl_deg))
    cos_i = math.cos(inc)
    sin_i = math.sin(inc)
    sin2_i = sin_i * sin_i

    n = math.sqrt(mu / (a ** 3))
    period_s = 2.0 * math.pi / n
    p = a * max(1e-12, 1.0 - e * e)
    re_p = Re / p

    raan_dot = -1.5 * n * J2 * (re_p ** 2) * cos_i
    argp_dot = 0.75 * n * J2 * (re_p ** 2) * (5.0 * cos_i * cos_i - 1.0)
    m0_dot = 0.75 * n * J2 * (re_p ** 2) * math.sqrt(max(1e-12, 1.0 - e * e)) * (3.0 * cos_i * cos_i - 1.0)

    if max_j >= 4:
        j4_fac = (15.0 / 16.0) * n * J4 * (re_p ** 4)
        raan_dot += j4_fac * cos_i * (1.0 + 1.5 * e * e) * (7.0 * sin2_i - 4.0)
        argp_dot += -(15.0 / 32.0) * n * J4 * (re_p ** 4) * (
            12.0 - 103.0 * sin2_i + (215.0 / 2.0) * sin2_i * sin2_i
        )

    j3_ecc_amp = abs(0.5 * (J3 / J2) * (Re / p) * sin_i) if max_j >= 3 else 0.0

    rad_s_to_deg_day = math.degrees(1.0) * 86400.0
    raan_deg_day = raan_dot * rad_s_to_deg_day
    argp_deg_day = argp_dot * rad_s_to_deg_day
    m0_deg_day = m0_dot * rad_s_to_deg_day

    is_sso = abs(raan_deg_day - 0.9856) < 0.08
    is_critical_inc = min(abs(incl_deg - 63.435), abs(incl_deg - 116.565)) < 0.5

    return {
        "period_s": period_s,
        "raan_deg_day": raan_deg_day,
        "argp_deg_day": argp_deg_day,
        "m0_deg_day": m0_deg_day,
        "j3_ecc_amp": j3_ecc_amp,
        "is_sso": is_sso,
        "is_critical_inc": is_critical_inc,
    }


# ---------------------------------------------------------------------------
# Adaptive Dormand–Prince RK4(5) Integrator (pure NumPy)
# ---------------------------------------------------------------------------
def _rk45_dopri_step(t: float, y: np.ndarray, h: float, deriv_fn) -> tuple[np.ndarray, float]:
    """Single Dormand-Prince RK4(5) step returning (5th-order y_next, error_norm)."""
    k1 = deriv_fn(t, y)
    k2 = deriv_fn(t + h * (1.0 / 5.0), y + h * (1.0 / 5.0) * k1)
    k3 = deriv_fn(t + h * (3.0 / 10.0), y + h * ((3.0 / 40.0) * k1 + (9.0 / 40.0) * k2))
    k4 = deriv_fn(
        t + h * (4.0 / 5.0),
        y + h * ((44.0 / 45.0) * k1 - (56.0 / 15.0) * k2 + (32.0 / 9.0) * k3),
    )
    k5 = deriv_fn(
        t + h * (8.0 / 9.0),
        y + h * ((19372.0 / 6561.0) * k1 - (25360.0 / 2187.0) * k2 + (64448.0 / 6561.0) * k3 - (212.0 / 729.0) * k4),
    )
    k6 = deriv_fn(
        t + h,
        y + h * (
            (9017.0 / 3168.0) * k1
            - (355.0 / 33.0) * k2
            + (46732.0 / 5247.0) * k3
            + (49.0 / 176.0) * k4
            - (5103.0 / 18656.0) * k5
        ),
    )
    y5 = y + h * (
        (35.0 / 384.0) * k1
        + (500.0 / 1113.0) * k3
        + (125.0 / 192.0) * k4
        - (2187.0 / 6784.0) * k5
        + (11.0 / 84.0) * k6
    )
    k7 = deriv_fn(t + h, y5)
    y4 = y + h * (
        (5179.0 / 57600.0) * k1
        + (7571.0 / 16695.0) * k3
        + (393.0 / 640.0) * k4
        - (92097.0 / 339200.0) * k5
        + (187.0 / 2100.0) * k6
        + (1.0 / 40.0) * k7
    )
    err = y5 - y4
    # Weighted error scale: position tol ~1e-3 km, velocity tol ~1e-6 km/s
    scale = np.array([1e-3, 1e-3, 1e-3, 1e-6, 1e-6, 1e-6], dtype=np.float64) + 1e-6 * np.abs(y5)
    err_norm = float(np.sqrt(np.mean((err / scale) ** 2)))
    return y5, err_norm


def _propagate_perturbed(
    a_km: float,
    e: float,
    incl_deg: float,
    raan_deg: float,
    argp_deg: float,
    ta_deg: float,
    duration_days: float = 5.0,
    max_j: int = 4,
    include_drag: bool = False,
    use_nrlmsise: bool = True,
    include_srp: bool = False,
    include_third_body: bool = False,
    area_m2: float = 1.0,
    mass_kg: float = 100.0,
    C_D: float = 2.2,
    C_R: float = 1.4,
    f107: float = 150.0,
    ap: float = 15.0,
    epoch_dt: datetime.datetime | None = None,
    dt: float = 60.0,
    max_steps: int = 12000,
) -> dict:
    """Adaptive Dormand-Prince RK4(5) orbit propagator with WGS-84, J2–J6, NRLMSISE-00 Drag, SRP & Sun/Moon."""
    a = float(a_km)
    e = float(e)
    h_ang = math.sqrt(mu * a * max(1e-12, 1.0 - e * e))
    R0, V0 = Orbit.sv_from_coe(h_ang, e, raan_deg, incl_deg, argp_deg, ta_deg)
    y = np.concatenate([np.asarray(R0, dtype=np.float64), np.asarray(V0, dtype=np.float64)])

    epoch = epoch_dt or datetime.datetime.now(datetime.timezone.utc)
    jd0 = _datetime_to_jd(epoch)

    w_earth = np.array([0.0, 0.0, OMEGA_EARTH], dtype=np.float64)
    atm_std = Atmosphere()
    msise_eval = _NRLMSISEDensityEvaluator(f107=f107, ap=ap) if (include_drag and use_nrlmsise) else None

    total_sec = max(600.0, float(duration_days) * 86400.0)
    sample_dt = total_sec / 320.0

    # Cache Sun/Moon vectors per ~30 min to keep 3rd-body + SRP ultra-fast
    ephem_cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}

    def _get_sun_moon(jd_cur: float) -> tuple[np.ndarray, np.ndarray]:
        bucket = int(round((jd_cur - jd0) * 48.0))
        res = ephem_cache.get(bucket)
        if res is None:
            res = (sun_position_eci(jd_cur), moon_position_eci(jd_cur))
            ephem_cache[bucket] = res
        return res

    def deriv(t_cur: float, state: np.ndarray) -> np.ndarray:
        r_c = state[:3]
        v_c = state[3:]
        rmag = float(np.linalg.norm(r_c))
        a_tot = -mu * r_c / (rmag ** 3) + zonal_acceleration(r_c, max_j=max_j)
        jd_cur = jd0 + t_cur / 86400.0

        if include_drag:
            lat_d, lon_d, alt_wgs = eci_to_geodetic_wgs84(r_c, jd_cur)
            if msise_eval is not None:
                rho = msise_eval.density_kg_m3(alt_wgs, lat_d, lon_d, jd_cur)
            else:
                rho = atm_std.atmosphere(alt_wgs)
            if rho > 0.0:
                v_rel = v_c - np.cross(w_earth, r_c)
                v_mag = float(np.linalg.norm(v_rel))
                if v_mag > 1e-12:
                    # rho (kg/m^3) * area (m^2) / mass (kg) * v^2 (km^2/s^2) * 1000 -> km/s^2
                    a_tot = a_tot - 0.5 * (C_D * area_m2 * rho / mass_kg) * v_mag * 1000.0 * v_rel

        if include_srp or include_third_body:
            r_sun, r_moon = _get_sun_moon(jd_cur)
            if include_srp:
                a_tot = a_tot + srp_acceleration(r_c, r_sun, cr=C_R, area_m2=area_m2, mass_kg=mass_kg)
            if include_third_body:
                a_tot = a_tot + third_body_acceleration(r_c, r_sun, MU_SUN)
                a_tot = a_tot + third_body_acceleration(r_c, r_moon, MU_MOON)

        return np.concatenate([v_c, a_tot])

    days_hist, alt_hist, sma_hist, ecc_hist, inc_hist, raan_hist, argp_hist = [], [], [], [], [], [], []
    eclipse_samples = 0
    reentered = False
    t_sec = 0.0
    h = max(10.0, min(float(dt), 180.0))
    h_min = 5.0
    h_max = max(120.0, min(900.0, total_sec / 60.0))
    next_sample = 0.0

    def _record(t_now: float, state: np.ndarray) -> float:
        nonlocal eclipse_samples
        jd_cur = jd0 + t_now / 86400.0
        _, _, alt_wgs = eci_to_geodetic_wgs84(state[:3], jd_cur)
        coe = Orbit.coe_from_sv(state[:3].tolist(), state[3:].tolist())
        days_hist.append(t_now / 86400.0)
        alt_hist.append(alt_wgs)
        sma_hist.append(coe[0])
        ecc_hist.append(coe[3])
        inc_hist.append(coe[8])
        raan_hist.append(coe[9])
        argp_hist.append(coe[10])
        if include_srp:
            r_sun, _ = _get_sun_moon(jd_cur)
            if earth_shadow_factor(state[:3], r_sun) < 0.5:
                eclipse_samples += 1
        return alt_wgs

    alt_cur = _record(0.0, y)
    steps = 0
    while t_sec < total_sec and steps < max_steps:
        if t_sec + h > total_sec:
            h = total_sec - t_sec
        y_next, err_norm = _rk45_dopri_step(t_sec, y, h, deriv)
        if err_norm <= 1.0 or h <= h_min + 1e-6:
            t_sec += h
            y = y_next
            steps += 1
            jd_cur = jd0 + t_sec / 86400.0
            _, _, alt_cur = eci_to_geodetic_wgs84(y[:3], jd_cur)
            if alt_cur <= 100.0:
                _record(t_sec, y)
                reentered = True
                break
            if t_sec >= next_sample or t_sec >= total_sec - 1e-6:
                _record(t_sec, y)
                next_sample = t_sec + sample_dt
            fac = 0.9 * (max(err_norm, 1e-6) ** -0.2)
            h = float(np.clip(h * min(2.0, max(0.3, fac)), h_min, h_max))
        else:
            fac = 0.9 * (err_norm ** -0.25)
            h = max(h_min, h * max(0.2, fac))

    secular = zonal_secular_rates(a, e, incl_deg, max_j=max_j)
    alt_loss = sma_hist[0] - sma_hist[-1]
    raan_shift = ((raan_hist[-1] - raan_hist[0] + 180.0) % 360.0) - 180.0
    argp_shift = ((argp_hist[-1] - argp_hist[0] + 180.0) % 360.0) - 180.0
    inc_shift = inc_hist[-1] - inc_hist[0]

    j_label = f"J2–J{max_j}" if max_j > 2 else "J2"
    parts = [f"Oblateness ({j_label})"]
    if include_drag:
        parts.insert(0, "NRLMSISE-00 Drag" if use_nrlmsise else "Std Drag")
    if include_srp:
        parts.append("SRP+Eclipse")
    if include_third_body:
        parts.append("Sun/Moon 3rd-Body")
    mode_label = " + ".join(parts)

    notes = []
    if secular["is_sso"]:
        notes.append("Sun-Synchronous regime (dΩ/dt ≈ +0.986°/day)")
    if secular["is_critical_inc"]:
        notes.append("Near Critical Inclination (frozen apogee, dω/dt ≈ 0)")
    if include_srp and len(days_hist) > 0:
        ecl_pct = 100.0 * eclipse_samples / len(days_hist)
        notes.append(f"Eclipse Fraction: {ecl_pct:.1f}%")
    if reentered:
        notes.append(f"Satellite re-entered (<100 km WGS-84) after {days_hist[-1]:.2f} days!")

    report = (
        f"=== {mode_label} ===\n"
        f"Integrator: Adaptive Dormand-Prince RK4(5) ({steps} steps) | WGS-84 Ellipsoid\n"
        f"Initial Orbit: a={a:.2f} km (WGS-84 Alt={alt_hist[0]:.1f} km), e={e:.5f}, i={incl_deg:.2f}°\n"
        f"Simulated Duration: {days_hist[-1]:.2f} days ({len(days_hist)} samples)\n"
        f"--- Analytical Zonal Secular Rates ({j_label}) ---\n"
        f"RAAN Drift (dΩ/dt):          {secular['raan_deg_day']:+.4f} deg/day\n"
        f"Arg. Perigee Drift (dω/dt):  {secular['argp_deg_day']:+.4f} deg/day\n"
        f"Mean Anomaly Drift (dM0/dt): {secular['m0_deg_day']:+.4f} deg/day\n"
        f"J3 Eccentricity Oscillation: ±{secular['j3_ecc_amp']:.6f}\n"
        f"--- Numerical RK4(5) Evolution ---\n"
        f"Semi-Major Axis Change Δa:   {-alt_loss:+.3f} km (Final a={sma_hist[-1]:.2f} km)\n"
        f"Final WGS-84 Altitude:       {alt_hist[-1]:.2f} km\n"
        f"Final Eccentricity:          {ecc_hist[-1]:.6f}\n"
        f"Inclination Drift Δi:        {inc_shift:+.4f} deg\n"
        f"Cumulative ΔΩ (RAAN):        {raan_shift:+.3f} deg\n"
        f"Cumulative Δω (ArgP):        {argp_shift:+.3f} deg\n"
    )
    if include_drag:
        atm_tag = f"NRLMSISE-00 (F10.7={f107:.0f}, Ap={ap:.0f})" if use_nrlmsise else "US Std Atmosphere"
        report += f"Drag Model: {atm_tag} | Area={area_m2:.3f} m², Mass={mass_kg:.2f} kg, Cd={C_D}\n"
    if include_srp:
        report += f"SRP Model: Conical Umbra/Penumbra | Cr={C_R:.2f}, Area={area_m2:.3f} m²\n"
    if notes:
        report += "Notes: " + " | ".join(notes) + "\n"

    summary = (
        f"{mode_label}: dΩ/dt={secular['raan_deg_day']:+.2f}°/d, Δa={-alt_loss:+.2f} km, Δi={inc_shift:+.3f}°"
    )
    return {
        "mode": mode_label,
        "days": days_hist,
        "altitude": alt_hist,
        "sma": sma_hist,
        "ecc": ecc_hist,
        "incl": inc_hist,
        "raan": raan_hist,
        "argp": argp_hist,
        "secular": secular,
        "reentered": reentered,
        "steps": steps,
        "summary": summary,
        "report": report,
    }


def propagate_oblateness(
    a_km: float,
    e: float,
    incl_deg: float,
    raan_deg: float,
    argp_deg: float,
    ta_deg: float,
    duration_days: float = 5.0,
    max_j: int = 4,
    dt: float = 60.0,
) -> dict:
    """Propagate satellite under Earth zonal harmonics (J2 through J6) via adaptive RK4(5)."""
    return _propagate_perturbed(
        a_km, e, incl_deg, raan_deg, argp_deg, ta_deg,
        duration_days=duration_days, max_j=max_j, include_drag=False, dt=dt,
    )


def propagate_drag_and_oblateness(
    a_km: float,
    e: float,
    incl_deg: float,
    raan_deg: float,
    argp_deg: float,
    ta_deg: float,
    area_m2: float = 1.0,
    mass_kg: float = 100.0,
    duration_days: float = 10.0,
    max_j: int = 4,
    C_D: float = 2.2,
    f107: float = 150.0,
    ap: float = 15.0,
    use_nrlmsise: bool = True,
    dt: float = 60.0,
) -> dict:
    """Propagate satellite under simultaneous Dynamic NRLMSISE-00 Drag + Zonal Harmonics (J2–J6)."""
    return _propagate_perturbed(
        a_km, e, incl_deg, raan_deg, argp_deg, ta_deg,
        duration_days=duration_days, max_j=max_j, include_drag=True,
        use_nrlmsise=use_nrlmsise, area_m2=area_m2, mass_kg=mass_kg,
        C_D=C_D, f107=f107, ap=ap, dt=dt,
    )


def propagate_full_force_model(
    a_km: float,
    e: float,
    incl_deg: float,
    raan_deg: float,
    argp_deg: float,
    ta_deg: float,
    area_m2: float = 1.0,
    mass_kg: float = 100.0,
    duration_days: float = 10.0,
    max_j: int = 6,
    include_drag: bool = True,
    use_nrlmsise: bool = True,
    include_srp: bool = True,
    include_third_body: bool = True,
    C_D: float = 2.2,
    C_R: float = 1.4,
    f107: float = 150.0,
    ap: float = 15.0,
    epoch_dt: datetime.datetime | None = None,
) -> dict:
    """Full high-fidelity force model: WGS-84 + J2–J6 + NRLMSISE-00 Drag + SRP/Eclipse + Sun/Moon."""
    return _propagate_perturbed(
        a_km, e, incl_deg, raan_deg, argp_deg, ta_deg,
        duration_days=duration_days, max_j=max_j,
        include_drag=include_drag, use_nrlmsise=use_nrlmsise,
        include_srp=include_srp, include_third_body=include_third_body,
        area_m2=area_m2, mass_kg=mass_kg, C_D=C_D, C_R=C_R,
        f107=f107, ap=ap, epoch_dt=epoch_dt,
    )
