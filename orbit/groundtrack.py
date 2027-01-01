"""Vectorized satellite ground-track computation with J2 secular perturbations."""

from __future__ import annotations

from datetime import datetime
from math import atan, cos, pi, radians, sin, sqrt, tan
import numpy as np

from methods.constants import J2, Re, mu, we
from orbit.orbit import Orbit


class GroundTrack:
    """Computes satellite ground-track coordinates (longitude/latitude) rapidly using NumPy."""

    @staticmethod
    def _propagate_elements(
        date: datetime,
        a: float,
        e: float,
        incl_deg: float,
        Wo_deg: float,
        wpo_deg: float,
        TAo_deg: float,
        n_periods: int,
        curve_d: int,
    ) -> dict:
        assert n_periods >= 1, "You must have at least one orbital period"
        assert curve_d >= 10, "Resolution (dpi) must be at least 10"

        Wo = radians(Wo_deg)
        TAo = radians(TAo_deg)
        wpo = radians(wpo_deg)
        incl = radians(incl_deg)

        T = 2.0 * (pi / sqrt(mu)) * (a ** 1.5)
        h = sqrt(mu * a * max(1e-12, 1.0 - e * e))

        # Initial eccentric & mean anomaly
        sqrt_ratio_inv = sqrt((1.0 - e) / (1.0 + e))
        sqrt_ratio = sqrt((1.0 + e) / (1.0 - e))

        Eo = 2.0 * atan(sqrt_ratio_inv * tan(TAo / 2.0))
        Mo = Eo - e * sin(Eo)
        to = (Mo * T) / (2.0 * pi)

        # Advance initial anomaly to current time if epoch is in the past
        seconds_elapsed = (datetime.now() - date).total_seconds()
        if seconds_elapsed > 0:
            M_now = (2.0 * pi / T) * (to + seconds_elapsed)
            E_now = Orbit.kepler_E(e, M_now)
            TAo = 2.0 * atan(tan(E_now / 2.0) * sqrt_ratio)
            Eo = 2.0 * atan(sqrt_ratio_inv * tan(TAo / 2.0))
            Mo = Eo - e * sin(Eo)
            to = (Mo * T) / (2.0 * pi)

        tf = to + n_periods * T
        fac = (-1.5 * sqrt(mu) * J2 * (Re * Re)) / (((1.0 - e * e) ** 2) * (a ** 3.5))
        Wdot = fac * cos(incl)
        wpdot = fac * (2.5 * (sin(incl) ** 2) - 2.0)

        n_pts = int(curve_d * n_periods)
        times = np.linspace(to, tf, n_pts, dtype=np.float64)

        M_vec = (2.0 * np.pi / T) * times
        E_vec = Orbit.kepler_E_vec(e, M_vec)
        TA_vec = 2.0 * np.arctan(np.tan(E_vec * 0.5) * sqrt_ratio)

        r_mag = (h * h / mu) / (1.0 + e * np.cos(TA_vec))
        rx_p = r_mag * np.cos(TA_vec)
        ry_p = r_mag * np.sin(TA_vec)

        W_vec = Wo + Wdot * times
        wp_vec = wpo + wpdot * times

        cW, sW = np.cos(W_vec), np.sin(W_vec)
        cw, sw = np.cos(wp_vec), np.sin(wp_vec)
        ci, si = cos(incl), sin(incl)

        # Direct analytical perifocal -> ECI transformation (equivalent to R1(W)^T R2(i)^T R3(wp)^T)
        # Matches original R = r @ (R1 @ R2 @ R3) where R1,R2,R3 are clockwise-sign matrices
        q11 = cW * cw - sW * ci * sw
        q12 = -cW * sw - sW * ci * cw
        q21 = sW * cw + cW * ci * sw
        q22 = -sW * sw + cW * ci * cw
        q31 = si * sw
        q32 = si * cw

        Rx = q11 * rx_p + q12 * ry_p
        Ry = q21 * rx_p + q22 * ry_p
        Rz = q31 * rx_p + q32 * ry_p

        # ECI -> ECEF rotation about Z by Earth rotation angle theta
        theta = we * (times - to)
        ct, st = np.cos(theta), np.sin(theta)
        r_rel_x = ct * Rx + st * Ry
        r_rel_y = -st * Rx + ct * Ry
        r_rel_z = Rz

        # Longitude (-180..180 deg) and Latitude (-90..90 deg)
        norm_r = np.sqrt(r_rel_x * r_rel_x + r_rel_y * r_rel_y + r_rel_z * r_rel_z)
        lat = np.degrees(np.arcsin(np.clip(r_rel_z / norm_r, -1.0, 1.0)))
        lon = np.degrees(np.arctan2(r_rel_y, r_rel_x))
        alt = norm_r - Re

        # Vis-viva orbital velocity (km/s)
        vel = np.sqrt(np.maximum(0.0, mu * (2.0 / norm_r - 1.0 / a)))

        delay = T / curve_d
        return {
            "coordinates": [lon.tolist(), lat.tolist()],
            "altitude": alt.tolist(),
            "velocity": vel.tolist(),
            "times": (times - to).tolist(),
            "period": T,
            "delay": delay,
            "semi_major_axis": a,
            "eccentricity": e,
            "inclination": incl_deg,
        }

    def fromRV(self, date, r, v, n_periods, curve_d):
        coe = Orbit.coe_from_sv(r, v)
        # coe = [a, h, H, e, E, period, energy, mean_n, incl_deg, RA_deg, w_deg, TA_deg]
        return self._propagate_elements(
            date=date,
            a=coe[0],
            e=coe[3],
            incl_deg=coe[8],
            Wo_deg=coe[9],
            wpo_deg=coe[10],
            TAo_deg=coe[11],
            n_periods=n_periods,
            curve_d=curve_d,
        )

    def fromClassic(self, date, rP, rA, Wo, TAo, wpo, incl, n_periods, curve_d):
        a = (rA + rP) / 2.0
        e = abs(rA - rP) / (rA + rP)
        return self._propagate_elements(
            date=date,
            a=a,
            e=e,
            incl_deg=incl,
            Wo_deg=Wo,
            wpo_deg=wpo,
            TAo_deg=TAo,
            n_periods=n_periods,
            curve_d=curve_d,
        )

    @staticmethod
    def instantaneous_state(
        a: float,
        e: float,
        incl_deg: float,
        Wo_deg: float,
        wpo_deg: float,
        TAo_deg: float,
        elapsed_sec: float,
    ) -> dict:
        """Compute instantaneous sub-satellite lat, lon, altitude (km), and speed (km/s)."""
        Wo = radians(Wo_deg)
        TAo = radians(TAo_deg)
        wpo = radians(wpo_deg)
        incl = radians(incl_deg)

        T = 2.0 * (pi / sqrt(mu)) * (a ** 1.5)
        h = sqrt(mu * a * max(1e-12, 1.0 - e * e))
        sqrt_ratio_inv = sqrt((1.0 - e) / (1.0 + e))
        sqrt_ratio = sqrt((1.0 + e) / (1.0 - e))

        Eo = 2.0 * atan(sqrt_ratio_inv * tan(TAo / 2.0))
        Mo = Eo - e * sin(Eo)
        to = (Mo * T) / (2.0 * pi)
        t = to + elapsed_sec

        fac = (-1.5 * sqrt(mu) * J2 * (Re * Re)) / (((1.0 - e * e) ** 2) * (a ** 3.5))
        W = Wo + fac * cos(incl) * t
        wp = wpo + fac * (2.5 * (sin(incl) ** 2) - 2.0) * t

        M = (2.0 * pi / T) * t
        E = Orbit.kepler_E(e, M)
        TA = 2.0 * atan(tan(E * 0.5) * sqrt_ratio)

        r_mag = (h * h / mu) / (1.0 + e * cos(TA))
        rx_p = r_mag * cos(TA)
        ry_p = r_mag * sin(TA)

        cW, sW = cos(W), sin(W)
        cw, sw = cos(wp), sin(wp)
        ci, si = cos(incl), sin(incl)

        Rx = (cW * cw - sW * ci * sw) * rx_p + (-cW * sw - sW * ci * cw) * ry_p
        Ry = (sW * cw + cW * ci * sw) * rx_p + (-sW * sw + cW * ci * cw) * ry_p
        Rz = (si * sw) * rx_p + (si * cw) * ry_p

        theta = we * elapsed_sec
        ct, st = cos(theta), sin(theta)
        rx = ct * Rx + st * Ry
        ry = -st * Rx + ct * Ry
        rz = Rz

        norm_r = sqrt(rx * rx + ry * ry + rz * rz)
        lat = float(np.degrees(np.arcsin(np.clip(rz / norm_r, -1.0, 1.0))))
        lon = float(np.degrees(np.arctan2(ry, rx)))
        alt = norm_r - Re
        vel = sqrt(max(0.0, mu * (2.0 / norm_r - 1.0 / a)))
        return {
            "lat": lat,
            "lon": lon,
            "alt": alt,
            "vel": vel,
            "period": T,
            "orbit_num": elapsed_sec / T,
        }
