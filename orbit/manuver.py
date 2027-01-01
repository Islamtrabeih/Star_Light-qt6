"""Orbital maneuvers engine: Hohmann, Bi-Elliptic, Plane Change, and Phasing (pure NumPy)."""

from __future__ import annotations

import math
import numpy as np

from methods.constants import Re, mu

G0 = 9.80665e-3  # Standard gravity in km/s^2 for Tsiolkovsky rocket equation


def _ellipse_xy(r_p: float, r_a: float, n_pts: int = 240, theta_start: float = 0.0, theta_end: float = 2.0 * math.pi, rot_rad: float = 0.0):
    """Return (x, y) in km for an ellipse with perigee r_p and apogee r_a."""
    a = 0.5 * (r_p + r_a)
    e = abs(r_a - r_p) / max(1e-9, r_a + r_p)
    p = a * (1.0 - e * e)
    theta = np.linspace(theta_start, theta_end, n_pts)
    r = p / (1.0 + e * np.cos(theta))
    x = r * np.cos(theta + rot_rad)
    y = r * np.sin(theta + rot_rad)
    return x, y


def _propellant_mass(delta_v_km_s: float, mass_kg: float | None, isp_s: float = 300.0) -> float | None:
    if mass_kg is None or mass_kg <= 0 or isp_s <= 0:
        return None
    ve = isp_s * G0  # km/s
    return float(mass_kg * (1.0 - math.exp(-abs(delta_v_km_s) / ve)))


class OrbitalManeuver:
    """Astrodynamics orbital transfer & rendezvous maneuver calculator."""

    @staticmethod
    def hohmann_transfer(r1_km: float, r2_km: float, mass_kg: float = 100.0, isp_s: float = 300.0) -> dict:
        r1 = float(r1_km)
        r2 = float(r2_km)
        if r1 <= Re or r2 <= Re:
            raise ValueError(f"Orbit radii must exceed Earth radius ({Re:.1f} km).")

        v1 = math.sqrt(mu / r1)
        v2 = math.sqrt(mu / r2)
        a_t = 0.5 * (r1 + r2)
        e_t = abs(r2 - r1) / (r1 + r2)
        v_t1 = math.sqrt(mu * (2.0 / r1 - 1.0 / a_t))
        v_t2 = math.sqrt(mu * (2.0 / r2 - 1.0 / a_t))

        dv1 = v_t1 - v1
        dv2 = v2 - v_t2
        dv_total = abs(dv1) + abs(dv2)
        t_transfer = math.pi * math.sqrt((a_t ** 3) / mu)
        prop_kg = _propellant_mass(dv_total, mass_kg, isp_s)

        # Geometry for plotting
        x1, y1 = _ellipse_xy(r1, r1)
        x2, y2 = _ellipse_xy(r2, r2)
        if r2 >= r1:
            xt, yt = _ellipse_xy(r1, r2, theta_start=0.0, theta_end=math.pi)
            burns = [
                {"x": r1, "y": 0.0, "label": f"Burn 1: {dv1:+.3f} km/s"},
                {"x": -r2, "y": 0.0, "label": f"Burn 2: {dv2:+.3f} km/s"},
            ]
        else:
            xt, yt = _ellipse_xy(r2, r1, theta_start=math.pi, theta_end=2.0 * math.pi, rot_rad=math.pi)
            burns = [
                {"x": r1, "y": 0.0, "label": f"Burn 1: {dv1:+.3f} km/s"},
                {"x": -r2, "y": 0.0, "label": f"Burn 2: {dv2:+.3f} km/s"},
            ]

        direction = "Orbit Raising" if r2 >= r1 else "Orbit Lowering"
        report = (
            f"=== Hohmann Transfer ({direction}) ===\n"
            f"Initial Radius r1:  {r1:.2f} km (Alt: {r1 - Re:.1f} km)\n"
            f"Target Radius r2:   {r2:.2f} km (Alt: {r2 - Re:.1f} km)\n"
            f"Transfer SMA a_t:   {a_t:.2f} km | Eccentricity e_t: {e_t:.5f}\n"
            f"Initial Speed v1:   {v1:.4f} km/s | Target Speed v2: {v2:.4f} km/s\n"
            f"Burn 1 (dv1):       {dv1:+.4f} km/s ({dv1 * 1000:+.1f} m/s)\n"
            f"Burn 2 (dv2):       {dv2:+.4f} km/s ({dv2 * 1000:+.1f} m/s)\n"
            f"Total Delta-V:      {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
            f"Transfer Time:      {t_transfer / 60.0:.2f} min ({t_transfer / 3600.0:.2f} hr)\n"
            f"Est. Propellant (m0={mass_kg:.1f} kg, Isp={isp_s:.0f} s): {prop_kg:.2f} kg"
        )
        return {
            "type": "Hohmann Transfer",
            "dv1": dv1,
            "dv2": dv2,
            "dv_total": dv_total,
            "transfer_time_s": t_transfer,
            "propellant_kg": prop_kg,
            "summary": f"Hohmann Δv = {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s) | T = {t_transfer / 60.0:.1f} min",
            "report": report,
            "curves": [
                {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.0, "name": f"Initial Orbit ({r1 - Re:.0f} km)"},
                {"x": x2, "y": y2, "color": "#80ED99", "width": 2.0, "name": f"Target Orbit ({r2 - Re:.0f} km)"},
                {"x": xt, "y": yt, "color": "#FFA500", "width": 2.6, "dash": True, "name": "Hohmann Transfer"},
            ],
            "burns": burns,
        }

    @staticmethod
    def bi_elliptic_transfer(
        r1_km: float, r2_km: float, rb_km: float, mass_kg: float = 1000.0, isp_s: float = 300.0
    ) -> dict:
        r1, r2, rb = float(r1_km), float(r2_km), float(rb_km)
        if r1 <= Re or r2 <= Re or rb <= max(r1, r2):
            raise ValueError(f"Bi-Elliptic requires r_b ({rb:.1f} km) > max(r1, r2) ({max(r1, r2):.1f} km).")

        v1 = math.sqrt(mu / r1)
        v2 = math.sqrt(mu / r2)
        at1 = 0.5 * (r1 + rb)
        at2 = 0.5 * (r2 + rb)

        vt1_p = math.sqrt(mu * (2.0 / r1 - 1.0 / at1))
        vt1_a = math.sqrt(mu * (2.0 / rb - 1.0 / at1))
        vt2_a = math.sqrt(mu * (2.0 / rb - 1.0 / at2))
        vt2_p = math.sqrt(mu * (2.0 / r2 - 1.0 / at2))

        dv1 = vt1_p - v1
        dv2 = vt2_a - vt1_a
        dv3 = v2 - vt2_p
        dv_total = abs(dv1) + abs(dv2) + abs(dv3)

        t1 = math.pi * math.sqrt((at1 ** 3) / mu)
        t2 = math.pi * math.sqrt((at2 ** 3) / mu)
        t_total = t1 + t2
        prop_kg = _propellant_mass(dv_total, mass_kg, isp_s)

        # Reference Hohmann comparison
        hoh = OrbitalManeuver.hohmann_transfer(r1, r2, mass_kg, isp_s)
        saving = hoh["dv_total"] - dv_total

        x1, y1 = _ellipse_xy(r1, r1)
        x2, y2 = _ellipse_xy(r2, r2)
        xt1, yt1 = _ellipse_xy(r1, rb, theta_start=0.0, theta_end=math.pi)
        xt2, yt2 = _ellipse_xy(r2, rb, theta_start=math.pi, theta_end=2.0 * math.pi)

        report = (
            f"=== Bi-Elliptic 3-Burn Transfer ===\n"
            f"r1 = {r1:.1f} km | r2 = {r2:.1f} km | Intermediate Apoapsis rb = {rb:.1f} km\n"
            f"Burn 1 (dv1 at r1): {dv1:+.4f} km/s ({dv1 * 1000:+.1f} m/s)\n"
            f"Burn 2 (dv2 at rb): {dv2:+.4f} km/s ({dv2 * 1000:+.1f} m/s)\n"
            f"Burn 3 (dv3 at r2): {dv3:+.4f} km/s ({dv3 * 1000:+.1f} m/s)\n"
            f"Total Delta-V:      {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
            f"Hohmann Reference:  {hoh['dv_total']:.4f} km/s (Diff: {saving:+.4f} km/s)\n"
            f"Transfer Time:      {t_total / 3600.0:.2f} hr (Leg 1: {t1 / 3600.0:.2f} hr, Leg 2: {t2 / 3600.0:.2f} hr)\n"
            f"Est. Propellant:    {prop_kg:.2f} kg (m0={mass_kg:.1f} kg, Isp={isp_s:.0f} s)"
        )
        return {
            "type": "Bi-Elliptic Transfer",
            "dv1": dv1,
            "dv2": dv2,
            "dv3": dv3,
            "dv_total": dv_total,
            "transfer_time_s": t_total,
            "propellant_kg": prop_kg,
            "summary": f"Bi-Elliptic Δv = {dv_total:.4f} km/s (vs Hohmann {hoh['dv_total']:.4f}) | T = {t_total / 3600.0:.1f} hr",
            "report": report,
            "curves": [
                {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.0, "name": "Initial Orbit"},
                {"x": x2, "y": y2, "color": "#80ED99", "width": 2.0, "name": "Target Orbit"},
                {"x": xt1, "y": yt1, "color": "#FFA500", "width": 2.4, "dash": True, "name": "Transfer Leg 1"},
                {"x": xt2, "y": yt2, "color": "#FF6B6B", "width": 2.4, "dash": True, "name": "Transfer Leg 2"},
            ],
            "burns": [
                {"x": r1, "y": 0.0, "label": f"dv1: {dv1:+.3f} km/s"},
                {"x": -rb, "y": 0.0, "label": f"dv2: {dv2:+.3f} km/s"},
                {"x": r2, "y": 0.0, "label": f"dv3: {dv3:+.3f} km/s"},
            ],
        }

    @staticmethod
    def plane_change(
        r1_km: float, r2_km: float, delta_incl_deg: float, mass_kg: float = 100.0, isp_s: float = 300.0
    ) -> dict:
        r1, r2 = float(r1_km), float(r2_km)
        di_rad = math.radians(abs(float(delta_incl_deg)))
        if r1 <= Re or r2 <= Re:
            raise ValueError(f"Orbit radii must exceed Earth radius ({Re:.1f} km).")

        x1, y1 = _ellipse_xy(r1, r1)
        if abs(r2 - r1) < 1.0:
            # Pure inclination plane change at radius r1
            v = math.sqrt(mu / r1)
            dv_total = 2.0 * v * math.sin(di_rad / 2.0)
            prop_kg = _propellant_mass(dv_total, mass_kg, isp_s)
            # Represent rotated plane visually as foreshortened ellipse
            x2 = x1
            y2 = y1 * math.cos(di_rad)
            report = (
                f"=== Pure Inclination Plane Change ===\n"
                f"Orbit Radius r:     {r1:.2f} km (Alt: {r1 - Re:.1f} km)\n"
                f"Orbital Speed v:    {v:.4f} km/s\n"
                f"Inclination Change: {delta_incl_deg:.3f} deg\n"
                f"Required Delta-V:   {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
                f"Est. Propellant:    {prop_kg:.2f} kg (m0={mass_kg:.1f} kg, Isp={isp_s:.0f} s)"
            )
            return {
                "type": "Plane Change",
                "dv_total": dv_total,
                "transfer_time_s": 0.0,
                "propellant_kg": prop_kg,
                "summary": f"Plane Change ({delta_incl_deg:.1f}°) Δv = {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)",
                "report": report,
                "curves": [
                    {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.2, "name": "Initial Plane"},
                    {"x": x2, "y": y2, "color": "#FFA500", "width": 2.4, "dash": True, "name": f"New Plane (Δi={delta_incl_deg:.1f}°)"},
                ],
                "burns": [{"x": r1, "y": 0.0, "label": f"Node Burn: {dv_total:.3f} km/s"}],
            }

        # Combined Hohmann + Apogee Plane Change (minimum Delta-V combined burn)
        v1 = math.sqrt(mu / r1)
        v2 = math.sqrt(mu / r2)
        a_t = 0.5 * (r1 + r2)
        v_t1 = math.sqrt(mu * (2.0 / r1 - 1.0 / a_t))
        v_t2 = math.sqrt(mu * (2.0 / r2 - 1.0 / a_t))
        dv1 = abs(v_t1 - v1)
        dv2 = math.sqrt(v_t2 * v_t2 + v2 * v2 - 2.0 * v_t2 * v2 * math.cos(di_rad))
        dv_total = dv1 + dv2
        dv_separate = dv1 + abs(v2 - v_t2) + 2.0 * v2 * math.sin(di_rad / 2.0)
        t_transfer = math.pi * math.sqrt((a_t ** 3) / mu)
        prop_kg = _propellant_mass(dv_total, mass_kg, isp_s)

        x2, y2 = _ellipse_xy(r2, r2)
        xt, yt = _ellipse_xy(min(r1, r2), max(r1, r2), theta_start=0.0, theta_end=math.pi)
        report = (
            f"=== Combined Hohmann + Plane Change ===\n"
            f"r1 = {r1:.1f} km -> r2 = {r2:.1f} km | Δi = {delta_incl_deg:.2f} deg\n"
            f"Burn 1 (Transfer Injection):   {dv1:.4f} km/s\n"
            f"Burn 2 (Circ. + Plane Change): {dv2:.4f} km/s\n"
            f"Combined Total Delta-V:        {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
            f"Separate Burns Delta-V:        {dv_separate:.4f} km/s (Saved: {dv_separate - dv_total:.4f} km/s)\n"
            f"Transfer Time:                 {t_transfer / 60.0:.2f} min\n"
            f"Est. Propellant:               {prop_kg:.2f} kg (m0={mass_kg:.1f} kg, Isp={isp_s:.0f} s)"
        )
        return {
            "type": "Combined Transfer + Plane Change",
            "dv1": dv1,
            "dv2": dv2,
            "dv_total": dv_total,
            "transfer_time_s": t_transfer,
            "propellant_kg": prop_kg,
            "summary": f"Combined Transfer + Δi({delta_incl_deg:.1f}°) Δv = {dv_total:.4f} km/s (saved {dv_separate - dv_total:.3f})",
            "report": report,
            "curves": [
                {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.0, "name": "Initial Orbit"},
                {"x": x2, "y": y2 * math.cos(di_rad), "color": "#80ED99", "width": 2.0, "name": "Target Inclined Orbit"},
                {"x": xt, "y": yt, "color": "#FFA500", "width": 2.5, "dash": True, "name": "Transfer Ellipse"},
            ],
            "burns": [
                {"x": r1, "y": 0.0, "label": f"dv1: {dv1:.3f} km/s"},
                {"x": -r2, "y": 0.0, "label": f"dv2+Δi: {dv2:.3f} km/s"},
            ],
        }

    @staticmethod
    def phasing_maneuver(
        r_km: float, phase_angle_deg: float, n_revolutions: int = 1, mass_kg: float = 100.0, isp_s: float = 300.0
    ) -> dict:
        r = float(r_km)
        n_rev = max(1, int(n_revolutions))
        theta_deg = float(phase_angle_deg)
        if r <= Re:
            raise ValueError(f"Orbit radius must exceed Earth radius ({Re:.1f} km).")

        T_target = 2.0 * math.pi * math.sqrt((r ** 3) / mu)
        # Positive phase_angle means target is ahead -> shorter phasing period to catch up
        dt_phase = (theta_deg / 360.0) * T_target
        T_phase = T_target - (dt_phase / n_rev)
        if T_phase <= 0:
            raise ValueError("Phase angle too large for 1 revolution; increase phasing revolutions.")

        a_p = (mu * ((T_phase / (2.0 * math.pi)) ** 2)) ** (1.0 / 3.0)
        r_other = 2.0 * a_p - r
        if r_other <= Re + 100.0:
            raise ValueError(
                f"Phasing orbit perigee ({r_other - Re:.1f} km) enters atmosphere; increase revolutions."
            )

        v_circ = math.sqrt(mu / r)
        v_phase = math.sqrt(mu * (2.0 / r - 1.0 / a_p))
        dv1 = v_phase - v_circ
        dv2 = -dv1
        dv_total = 2.0 * abs(dv1)
        total_time = n_rev * T_phase
        prop_kg = _propellant_mass(dv_total, mass_kg, isp_s)

        x1, y1 = _ellipse_xy(r, r)
        r_p_ph, r_a_ph = min(r, r_other), max(r, r_other)
        rot = math.pi if r_other < r else 0.0
        xp, yp = _ellipse_xy(r_p_ph, r_a_ph, rot_rad=rot)

        report = (
            f"=== Orbital Phasing Rendezvous ===\n"
            f"Target Circular Radius: {r:.2f} km (Period: {T_target / 60.0:.2f} min)\n"
            f"Phase Angle to Close:   {theta_deg:+.2f} deg over {n_rev} phasing rev(s)\n"
            f"Phasing Orbit SMA:      {a_p:.2f} km (Period: {T_phase / 60.0:.2f} min)\n"
            f"Phasing Apsides:        Perigee={r_p_ph - Re:.1f} km | Apogee={r_a_ph - Re:.1f} km\n"
            f"Burn 1 (Enter Phasing): {dv1:+.4f} km/s | Burn 2 (Match): {dv2:+.4f} km/s\n"
            f"Total Delta-V:          {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
            f"Total Rendezvous Time:  {total_time / 60.0:.2f} min ({total_time / 3600.0:.2f} hr)\n"
            f"Est. Propellant:        {prop_kg:.2f} kg (m0={mass_kg:.1f} kg, Isp={isp_s:.0f} s)"
        )
        return {
            "type": "Phasing Maneuver",
            "dv1": dv1,
            "dv2": dv2,
            "dv_total": dv_total,
            "transfer_time_s": total_time,
            "propellant_kg": prop_kg,
            "summary": f"Phasing ({theta_deg:+.1f}°, {n_rev} rev) Δv = {dv_total:.4f} km/s | T = {total_time / 60.0:.1f} min",
            "report": report,
            "curves": [
                {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.0, "name": "Target Circular Orbit"},
                {"x": xp, "y": yp, "color": "#FFA500", "width": 2.5, "dash": True, "name": "Phasing Orbit"},
            ],
            "burns": [{"x": r, "y": 0.0, "label": f"dv1/dv2: ±{abs(dv1):.3f} km/s"}],
        }

    @staticmethod
    def _stumpff(z: float) -> tuple[float, float]:
        """Stumpff functions C(z) and S(z) for universal-variable Lambert solver."""
        if z > 1e-6:
            sz = math.sqrt(z)
            return (1.0 - math.cos(sz)) / z, (sz - math.sin(sz)) / (sz ** 3)
        if z < -1e-6:
            sz = math.sqrt(-z)
            return (math.cosh(sz) - 1.0) / (-z), (math.sinh(sz) - sz) / (sz ** 3)
        return 0.5 - z / 24.0, (1.0 / 6.0) - z / 120.0

    @staticmethod
    def lambert_transfer(
        r1_km: float,
        r2_km: float,
        transfer_angle_deg: float = 120.0,
        tof_min: float = 90.0,
        mass_kg: float = 100.0,
        isp_s: float = 310.0,
    ) -> dict:
        """Universal-variable Lambert intercept/rendezvous solver between circular orbits r1 and r2."""
        r1 = float(r1_km)
        r2 = float(r2_km)
        if r1 <= Re or r2 <= Re:
            raise ValueError(f"Orbit radii must exceed Earth radius ({Re:.1f} km).")

        dtheta_deg = float(transfer_angle_deg) % 360.0
        if dtheta_deg < 5.0 or dtheta_deg > 355.0 or abs(dtheta_deg - 180.0) < 1e-2:
            dtheta_deg = 120.0 if abs(dtheta_deg - 180.0) >= 1e-2 else 179.0
        dtheta = math.radians(dtheta_deg)
        dt_sec = max(60.0, float(tof_min) * 60.0)

        r1_vec = np.array([r1, 0.0, 0.0], dtype=np.float64)
        r2_vec = np.array([r2 * math.cos(dtheta), r2 * math.sin(dtheta), 0.0], dtype=np.float64)
        tm = 1.0 if dtheta < math.pi else -1.0
        A = tm * math.sqrt(r1 * r2 * (1.0 + math.cos(dtheta)))
        if abs(A) < 1e-9:
            raise ValueError("Lambert transfer angle too close to 180 deg; adjust Δθ slightly.")

        sqrt_mu = math.sqrt(mu)

        def _tof_of_z(z: float) -> float:
            C, S = OrbitalManeuver._stumpff(z)
            if C <= 1e-12:
                return float("nan")
            y = r1 + r2 + A * (z * S - 1.0) / math.sqrt(C)
            if y <= 0.0:
                return -1.0
            chi = math.sqrt(y / C)
            return ((chi ** 3) * S + A * math.sqrt(y)) / sqrt_mu

        # Bracket z cleanly so y(z) > 0 and t(z_lo) < dt_sec < t(z_hi)
        z_lo, z_hi = -4.0 * math.pi, 4.0 * math.pi * math.pi - 0.1
        while _tof_of_z(z_lo) < 0.0 and z_lo < z_hi - 1e-3:
            z_lo += 0.25
        for _ in range(30):
            if _tof_of_z(z_hi) >= dt_sec:
                break
            z_hi = 0.5 * (z_hi + 4.0 * math.pi * math.pi)

        z = 0.0
        for _ in range(80):
            z = 0.5 * (z_lo + z_hi)
            t_val = _tof_of_z(z)
            if t_val < 0.0 or t_val < dt_sec:
                z_lo = z
            else:
                z_hi = z
            if abs(t_val - dt_sec) < 1e-4 or (z_hi - z_lo) < 1e-10:
                break

        C, S = OrbitalManeuver._stumpff(z)
        y = max(1e-9, r1 + r2 + A * (z * S - 1.0) / math.sqrt(C))
        f = 1.0 - y / r1
        g = A * math.sqrt(y / mu)
        g_dot = 1.0 - y / r2

        v1_tr = (r2_vec - f * r1_vec) / g
        v2_tr = (g_dot * r2_vec - r1_vec) / g

        # Initial & target circular velocity vectors
        v1_circ = np.array([0.0, math.sqrt(mu / r1), 0.0], dtype=np.float64)
        v2_circ = np.array([-math.sin(dtheta), math.cos(dtheta), 0.0], dtype=np.float64) * math.sqrt(mu / r2)

        dv1 = float(np.linalg.norm(v1_tr - v1_circ))
        dv2 = float(np.linalg.norm(v2_circ - v2_tr))
        dv_total = dv1 + dv2
        prop_kg = _propellant_mass(dv_total, mass_kg, isp_s)

        # Propagate the exact Lambert arc (RK4) for crisp 2D transfer visualization
        n_arc = 160
        dt_step = dt_sec / n_arc
        r_p_cur, v_p_cur = r1_vec.copy(), v1_tr.copy()
        xt, yt = [float(r_p_cur[0])], [float(r_p_cur[1])]
        for _ in range(n_arc):
            def _acc(rc):
                return -mu * rc / (float(np.linalg.norm(rc)) ** 3)
            k1r, k1v = v_p_cur, _acc(r_p_cur)
            k2r, k2v = v_p_cur + 0.5 * dt_step * k1v, _acc(r_p_cur + 0.5 * dt_step * k1r)
            k3r, k3v = v_p_cur + 0.5 * dt_step * k2v, _acc(r_p_cur + 0.5 * dt_step * k2r)
            k4r, k4v = v_p_cur + dt_step * k3v, _acc(r_p_cur + dt_step * k3r)
            r_p_cur = r_p_cur + (dt_step / 6.0) * (k1r + 2 * k2r + 2 * k3r + k4r)
            v_p_cur = v_p_cur + (dt_step / 6.0) * (k1v + 2 * k2v + 2 * k3v + k4v)
            xt.append(float(r_p_cur[0]))
            yt.append(float(r_p_cur[1]))

        x1, y1 = _ellipse_xy(r1, r1)
        x2, y2 = _ellipse_xy(r2, r2)
        report = (
            f"=== Lambert Two-Point Intercept / Rendezvous ===\n"
            f"Departure r1:       {r1:.1f} km (Alt: {r1 - Re:.1f} km)\n"
            f"Arrival r2:         {r2:.1f} km (Alt: {r2 - Re:.1f} km)\n"
            f"Transfer Angle Δθ:  {dtheta_deg:.2f} deg | Time of Flight: {dt_sec / 60.0:.1f} min ({dt_sec / 3600.0:.2f} hr)\n"
            f"Departure Burn dv1: {dv1:.4f} km/s ({dv1 * 1000:.1f} m/s)\n"
            f"Arrival Burn dv2:   {dv2:.4f} km/s ({dv2 * 1000:.1f} m/s)\n"
            f"Total Delta-V:      {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
            f"Est. Propellant:    {prop_kg:.2f} kg (m0={mass_kg:.1f} kg, Isp={isp_s:.0f} s)"
        )
        return {
            "type": "Lambert Transfer",
            "dv1": dv1,
            "dv2": dv2,
            "dv_total": dv_total,
            "transfer_time_s": dt_sec,
            "propellant_kg": prop_kg,
            "summary": f"Lambert ({dtheta_deg:.0f}°, {dt_sec / 60.0:.0f} min) Δv = {dv_total:.4f} km/s",
            "report": report,
            "curves": [
                {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.0, "name": "Departure Orbit"},
                {"x": x2, "y": y2, "color": "#80ED99", "width": 2.0, "name": "Target Orbit"},
                {"x": np.asarray(xt), "y": np.asarray(yt), "color": "#FFA500", "width": 2.6, "dash": True, "name": "Lambert Arc"},
            ],
            "burns": [
                {"x": float(r1_vec[0]), "y": float(r1_vec[1]), "label": f"dv1: {dv1:.3f} km/s"},
                {"x": float(r2_vec[0]), "y": float(r2_vec[1]), "label": f"dv2: {dv2:.3f} km/s"},
            ],
        }

    @staticmethod
    def low_thrust_spiral(
        r1_km: float,
        r2_km: float,
        delta_incl_deg: float = 0.0,
        thrust_n: float = 0.15,
        mass_kg: float = 250.0,
        isp_s: float = 1600.0,
    ) -> dict:
        """Edelbaum continuous low-thrust electric/ion propulsion spiral transfer."""
        r1, r2 = float(r1_km), float(r2_km)
        if r1 <= Re or r2 <= Re:
            raise ValueError(f"Orbit radii must exceed Earth radius ({Re:.1f} km).")
        di_rad = math.radians(abs(float(delta_incl_deg)))
        v1 = math.sqrt(mu / r1)
        v2 = math.sqrt(mu / r2)

        # Edelbaum analytic Delta-V for simultaneous radius + inclination spiral
        dv_total = math.sqrt(max(0.0, v1 * v1 + v2 * v2 - 2.0 * v1 * v2 * math.cos(0.5 * math.pi * di_rad)))
        prop_kg = _propellant_mass(dv_total, mass_kg, isp_s) or 0.0
        ve_m_s = float(isp_s) * 9.80665
        mdot = max(1e-9, float(thrust_n) / ve_m_s)  # kg/s
        burn_sec = prop_kg / mdot
        burn_days = burn_sec / 86400.0

        # Estimate spiral revolutions using average orbital period
        t_avg = 2.0 * math.pi * math.sqrt(((0.5 * (r1 + r2)) ** 3) / mu)
        n_revs = burn_sec / max(1.0, t_avg)

        # Illustrative multi-turn spiral curve between r1 and r2
        vis_turns = max(2.5, min(9.0, n_revs))
        theta = np.linspace(0.0, 2.0 * math.pi * vis_turns, 500)
        frac = theta / theta[-1]
        r_sp = r1 + (r2 - r1) * frac
        x_sp = r_sp * np.cos(theta)
        y_sp = r_sp * np.sin(theta)
        x1, y1 = _ellipse_xy(r1, r1)
        x2, y2 = _ellipse_xy(r2, r2)

        report = (
            f"=== Continuous Low-Thrust Spiral (Edelbaum Electric Propulsion) ===\n"
            f"Initial Radius r1:    {r1:.1f} km (Alt: {r1 - Re:.1f} km)\n"
            f"Target Radius r2:     {r2:.1f} km (Alt: {r2 - Re:.1f} km) | Δi: {delta_incl_deg:.2f}°\n"
            f"Edelbaum Total Δv:    {dv_total:.4f} km/s ({dv_total * 1000:.1f} m/s)\n"
            f"Thruster Specs:       Thrust={thrust_n:.3f} N | Isp={isp_s:.0f} s | m0={mass_kg:.1f} kg\n"
            f"Propellant Required:  {prop_kg:.2f} kg ({100.0 * prop_kg / max(1e-6, mass_kg):.1f}% mass fraction)\n"
            f"Continuous Burn Time: {burn_days:.1f} days ({n_revs:.0f} spiral revolutions)"
        )
        return {
            "type": "Low-Thrust Spiral",
            "dv_total": dv_total,
            "transfer_time_s": burn_sec,
            "propellant_kg": prop_kg,
            "summary": f"Low-Thrust Spiral Δv = {dv_total:.3f} km/s | {burn_days:.1f} days | {prop_kg:.1f} kg prop",
            "report": report,
            "curves": [
                {"x": x1, "y": y1, "color": "#40E0D0", "width": 2.0, "name": "Initial Orbit"},
                {"x": x2, "y": y2, "color": "#80ED99", "width": 2.0, "name": "Target Orbit"},
                {"x": x_sp, "y": y_sp, "color": "#ED6EA0", "width": 2.2, "name": "Electric Spiral"},
            ],
            "burns": [
                {"x": r1, "y": 0.0, "label": "Thruster ON"},
                {"x": float(x_sp[-1]), "y": float(y_sp[-1]), "label": "Target Reached"},
            ],
        }
