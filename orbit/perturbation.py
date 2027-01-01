"""Orbital perturbations: Zonal Harmonics (J2–J6) Oblateness and Combined Drag + Oblateness (pure NumPy)."""

from __future__ import annotations

import math
import numpy as np

from methods.constants import Re, mu
from orbit.lifetime import Atmosphere
from orbit.orbit import Orbit

# Earth WGS-84 / EGM96 Zonal Harmonic Coefficients
J2 = 1.08262668e-3
J3 = -2.53265648e-6
J4 = -1.61962159e-6
J5 = -2.27296082e-7
J6 = 5.40681239e-7

ZONAL_PRESETS = {
    "J2 Only": 2,
    "J2 + J3": 3,
    "J2 + J3 + J4": 4,
    "Full J2–J6": 6,
}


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
    re_r = Re * inv_r

    ax = ay = az = 0.0

    # J2 term
    if max_j >= 2:
        c2 = -1.5 * J2 * mu * (Re ** 2) / (r ** 5)
        f2_xy = 1.0 - 5.0 * z2
        f2_z = 3.0 - 5.0 * z2
        ax += c2 * x * f2_xy
        ay += c2 * y * f2_xy
        az += c2 * z * f2_z

    # J3 term
    if max_j >= 3:
        c3 = -2.5 * J3 * mu * (Re ** 3) / (r ** 7)
        f3_xy = 3.0 * z - 7.0 * z * z2
        ax += c3 * x * f3_xy
        ay += c3 * y * f3_xy
        az += c3 * (6.0 * z * z - 7.0 * z * z * z2 - 0.6 * r2)

    # J4 term
    if max_j >= 4:
        c4 = (15.0 / 8.0) * J4 * mu * (Re ** 4) / (r ** 7)
        z4 = z2 * z2
        f4_xy = 1.0 - 14.0 * z2 + 21.0 * z4
        f4_z = 5.0 - (70.0 / 3.0) * z2 + 21.0 * z4
        ax += c4 * x * f4_xy
        ay += c4 * y * f4_xy
        az += c4 * z * f4_z

    # J5 term
    if max_j >= 5:
        c5 = (3.0 / 8.0) * J5 * mu * (Re ** 5) / (r ** 9)
        z4 = z2 * z2
        f5_xy = 35.0 * z - 210.0 * z * z2 + 231.0 * z * z4
        ax += c5 * x * f5_xy
        ay += c5 * y * f5_xy
        az += c5 * (105.0 * z * z - 315.0 * z * z * z2 + 231.0 * z * z * z4 - 5.0 * r2)

    # J6 term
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


def zonal_secular_rates(a_km: float, e: float, incl_deg: float, max_j: int = 4) -> dict:
    """Compute analytical secular drift rates (deg/day) from J2 (+ J4 secular + J3 long-period)."""
    a = float(a_km)
    e = float(e)
    inc = math.radians(float(incl_deg))
    cos_i = math.cos(inc)
    sin_i = math.sin(inc)
    sin2_i = sin_i * sin_i

    n = math.sqrt(mu / (a ** 3))  # rad/s
    period_s = 2.0 * math.pi / n
    p = a * max(1e-12, 1.0 - e * e)
    re_p = Re / p

    # J2 secular rates (rad/s)
    raan_dot = -1.5 * n * J2 * (re_p ** 2) * cos_i
    argp_dot = 0.75 * n * J2 * (re_p ** 2) * (5.0 * cos_i * cos_i - 1.0)
    m0_dot = 0.75 * n * J2 * (re_p ** 2) * math.sqrt(max(1e-12, 1.0 - e * e)) * (3.0 * cos_i * cos_i - 1.0)

    # Add J4 secular corrections if max_j >= 4
    if max_j >= 4:
        j4_fac = (15.0 / 16.0) * n * J4 * (re_p ** 4)
        raan_dot += j4_fac * cos_i * (1.0 + 1.5 * e * e) * (7.0 * sin2_i - 4.0)
        argp_dot += -(15.0 / 32.0) * n * J4 * (re_p ** 4) * (
            (12.0 - 103.0 * sin2_i + (215.0 / 2.0) * sin2_i * sin2_i)
        )

    # J3 long-period frozen-orbit eccentricity amplitude
    j3_ecc_amp = abs(0.5 * (J3 / J2) * (Re / p) * sin_i) if max_j >= 3 else 0.0

    rad_s_to_deg_day = math.degrees(1.0) * 86400.0
    raan_deg_day = raan_dot * rad_s_to_deg_day
    argp_deg_day = argp_dot * rad_s_to_deg_day
    m0_deg_day = m0_dot * rad_s_to_deg_day

    # Sun-synchronous condition: dOmega/dt ≈ +0.9856 deg/day
    sso_diff = abs(raan_deg_day - 0.9856)
    is_sso = sso_diff < 0.08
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


def _rk4_step(r: np.ndarray, v: np.ndarray, dt: float, accel_fn):
    a1 = accel_fn(r, v)
    k1_r, k1_v = v, a1

    r2, v2 = r + 0.5 * dt * k1_r, v + 0.5 * dt * k1_v
    a2 = accel_fn(r2, v2)
    k2_r, k2_v = v2, a2

    r3, v3 = r + 0.5 * dt * k2_r, v + 0.5 * dt * k2_v
    a3 = accel_fn(r3, v3)
    k3_r, k3_v = v3, a3

    r4, v4 = r + dt * k3_r, v + dt * k3_v
    a4 = accel_fn(r4, v4)
    k4_r, k4_v = v4, a4

    r_new = r + (dt / 6.0) * (k1_r + 2.0 * k2_r + 2.0 * k3_r + k4_r)
    v_new = v + (dt / 6.0) * (k1_v + 2.0 * k2_v + 2.0 * k3_v + k4_v)
    return r_new, v_new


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
    area_m2: float = 1.0,
    mass_kg: float = 100.0,
    C_D: float = 2.2,
    dt: float = 60.0,
    max_steps: int = 12000,
) -> dict:
    """Fast RK4 orbit propagator supporting Zonal Harmonics (J2–J6) and optional Atmospheric Drag."""
    a = float(a_km)
    e = float(e)
    h_ang = math.sqrt(mu * a * max(1e-12, 1.0 - e * e))
    R0, V0 = Orbit.sv_from_coe(h_ang, e, raan_deg, incl_deg, argp_deg, ta_deg)
    r = np.asarray(R0, dtype=np.float64)
    v = np.asarray(V0, dtype=np.float64)

    atm = Atmosphere()
    total_sec = max(600.0, float(duration_days) * 86400.0)
    n_steps = min(max_steps, max(100, int(total_sec / dt)))
    eff_dt = total_sec / n_steps
    sample_stride = max(1, n_steps // 360)

    def accel(r_c: np.ndarray, v_c: np.ndarray) -> np.ndarray:
        rmag = float(np.linalg.norm(r_c))
        a_grav = -mu * r_c / (rmag ** 3)
        a_zonal = zonal_acceleration(r_c, max_j=max_j)
        if include_drag:
            a_drag = atm.drag_coefficient(r_c, v_c, area_m2, mass_kg, C_D)
            return a_grav + a_zonal + a_drag
        return a_grav + a_zonal

    days_hist, alt_hist, sma_hist, ecc_hist, inc_hist, raan_hist, argp_hist = [], [], [], [], [], [], []
    reentered = False
    t_sec = 0.0

    for step in range(n_steps + 1):
        rmag = float(np.linalg.norm(r))
        alt = rmag - Re
        if step % sample_stride == 0 or alt <= 100.0 or step == n_steps:
            coe = Orbit.coe_from_sv(r.tolist(), v.tolist())
            days_hist.append(t_sec / 86400.0)
            alt_hist.append(alt)
            sma_hist.append(coe[0])
            ecc_hist.append(coe[3])
            inc_hist.append(coe[8])
            raan_hist.append(coe[9])
            argp_hist.append(coe[10])
        if alt <= 100.0:
            reentered = True
            break
        if step < n_steps:
            r, v = _rk4_step(r, v, eff_dt, accel)
            t_sec += eff_dt

    secular = zonal_secular_rates(a, e, incl_deg, max_j=max_j)
    alt_loss = sma_hist[0] - sma_hist[-1]
    raan_shift = ((raan_hist[-1] - raan_hist[0] + 180.0) % 360.0) - 180.0
    argp_shift = ((argp_hist[-1] - argp_hist[0] + 180.0) % 360.0) - 180.0

    j_label = f"J2–J{max_j}" if max_j > 2 else "J2"
    mode_label = f"Drag + Oblateness ({j_label})" if include_drag else f"Oblateness Zonal Harmonics ({j_label})"

    notes = []
    if secular["is_sso"]:
        notes.append("Sun-Synchronous regime (dΩ/dt ≈ +0.986°/day)")
    if secular["is_critical_inc"]:
        notes.append("Near Critical Inclination (frozen apogee, dω/dt ≈ 0)")
    if reentered:
        notes.append(f"Satellite re-entered (<100 km) after {days_hist[-1]:.2f} days!")

    report = (
        f"=== {mode_label} ===\n"
        f"Initial Orbit: a={a:.2f} km (Alt={a - Re:.1f} km), e={e:.5f}, i={incl_deg:.2f}°\n"
        f"Simulated Duration: {days_hist[-1]:.2f} days ({len(days_hist)} samples)\n"
        f"--- Analytical Zonal Secular Rates ({j_label}) ---\n"
        f"RAAN Drift (dΩ/dt):          {secular['raan_deg_day']:+.4f} deg/day\n"
        f"Arg. Perigee Drift (dω/dt):  {secular['argp_deg_day']:+.4f} deg/day\n"
        f"Mean Anomaly Drift (dM0/dt): {secular['m0_deg_day']:+.4f} deg/day\n"
        f"J3 Eccentricity Oscillation: ±{secular['j3_ecc_amp']:.6f}\n"
        f"--- Numerical RK4 Evolution ---\n"
        f"Semi-Major Axis Change Δa:   {-alt_loss:+.3f} km (Final a={sma_hist[-1]:.2f} km)\n"
        f"Final Altitude:              {alt_hist[-1]:.2f} km\n"
        f"Final Eccentricity:          {ecc_hist[-1]:.6f}\n"
        f"Cumulative ΔΩ (RAAN):        {raan_shift:+.3f} deg\n"
        f"Cumulative Δω (ArgP):        {argp_shift:+.3f} deg\n"
    )
    if include_drag:
        report += f"Drag Parameters: Area={area_m2:.3f} m², Mass={mass_kg:.2f} kg, Cd={C_D}\n"
    if notes:
        report += "Notes: " + " | ".join(notes) + "\n"

    summary = (
        f"{mode_label}: dΩ/dt={secular['raan_deg_day']:+.2f}°/d, dω/dt={secular['argp_deg_day']:+.2f}°/d"
        + (f", Δa={-alt_loss:+.2f} km" if include_drag else "")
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
    """Propagate satellite under Earth zonal harmonics (J2 through J6)."""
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
    dt: float = 60.0,
) -> dict:
    """Propagate satellite under simultaneous Atmospheric Drag + Zonal Harmonics (J2–J6)."""
    return _propagate_perturbed(
        a_km, e, incl_deg, raan_deg, argp_deg, ta_deg,
        duration_days=duration_days, max_j=max_j, include_drag=True,
        area_m2=area_m2, mass_kg=mass_kg, C_D=C_D, dt=dt,
    )
