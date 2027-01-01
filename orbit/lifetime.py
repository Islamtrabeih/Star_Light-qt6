"""Fast orbital lifetime and atmospheric drag decay calculations."""

from __future__ import annotations

from bisect import bisect_right
from math import exp, pi, sqrt
import numpy as np

from methods.constants import Re, mu
from orbit.orbit import Orbit

_ATM_H = [
    0, 25, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 180,
    200, 250, 300, 350, 400, 450, 500, 600, 700, 800, 900, 1000,
]
_ATM_RHO = [
    1.225, 4.008e-2, 1.841e-2, 3.996e-3, 1.027e-3, 3.097e-4, 8.283e-5, 1.846e-5,
    3.416e-6, 5.606e-7, 9.708e-8, 2.222e-8, 8.152e-9, 3.831e-9, 2.076e-9,
    5.194e-10, 2.541e-10, 6.073e-11, 1.916e-11, 7.014e-12, 2.803e-12, 1.184e-12,
    5.215e-13, 1.137e-13, 3.070e-14, 1.136e-14, 5.759e-15, 3.561e-15,
]
_ATM_SH = [
    7.310, 7.310, 6.427, 6.546, 7.360, 8.342, 7.583, 6.661, 5.927, 5.533,
    5.703, 6.782, 9.973, 13.243, 16.322, 21.652, 27.974, 34.934, 43.342,
    49.755, 54.513, 58.019, 60.980, 65.654, 76.377, 100.587, 147.203, 208.020,
]


class CalassicalLifetime:
    """Classical orbital lifetime estimation under atmospheric drag."""

    def __init__(self, sat_mass, sat_area, sat_height):
        self.sat_mass = max(1e-6, float(sat_mass))
        self.sat_area = max(1e-6, float(sat_area))
        self.initial_height = float(sat_height)
        self.sat_height = self.initial_height
        self.re = 6378137.0
        self.me = 5.98e24
        self.ge = 6.67e-11
        self.t0 = 0.0
        self.dt = 0.1
        self.d9 = self.dt * 86400.0
        self.r = self.re + self.sat_height * 1000.0
        self.p = 2.0 * pi * sqrt((self.r ** 3) / (self.me * self.ge))
        self.history_days: list[float] = []
        self.history_alt: list[float] = []

    def _reset(self):
        self.sat_height = self.initial_height
        self.t0 = 0.0
        self.r = self.re + self.sat_height * 1000.0
        self.p = 2.0 * pi * sqrt((self.r ** 3) / (self.me * self.ge))
        self.history_days = [0.0]
        self.history_alt = [self.sat_height]

    def sfu_lifetime(self, geomagnetic_index, sfu, max_days: float = 36500.0) -> float:
        """Compute lifetime (days) using solar flux (F10.7) and geomagnetic index Ap."""
        self._reset()
        h = self.sat_height
        r = self.r
        p = self.p
        coeff = 3.0 * pi * (self.sat_area / self.sat_mass) * self.d9
        gm_4pi2 = (self.ge * self.me) / (4.0 * pi * pi)
        base_num = 900.0 + 2.5 * (float(sfu) - 70.0) + 1.5 * float(geomagnetic_index)
        step = 0
        while h > 100.0 and self.t0 < max_days:
            denom = max(1.0, 27.0 - 0.012 * (h - 200.0))
            sh = base_num / denom
            dn = 6e-10 * exp(-(h - 175.0) / sh)
            dp = coeff * r * dn
            p = max(1.0, p - dp)
            self.t0 += self.dt
            r = (gm_4pi2 * p * p) ** (1.0 / 3.0)
            h = (r - self.re) / 1000.0
            step += 1
            if step % 10 == 0 or h <= 100.0:
                self.history_days.append(self.t0)
                self.history_alt.append(max(100.0, h))
        self.sat_height, self.r, self.p = h, r, p
        return round(self.t0, 2)

    def std_density_lifetime(self, height=None, max_days: float = 36500.0) -> float:
        """Compute lifetime (days) using standard barometric exponential atmosphere."""
        if height is not None:
            self.initial_height = float(height)
        self._reset()
        h = self.sat_height
        r = self.r
        p = self.p
        coeff = 3.0 * pi * (self.sat_area / self.sat_mass) * self.d9
        gm_4pi2 = (self.ge * self.me) / (4.0 * pi * pi)
        atm = Atmosphere()
        step = 0
        while h > 100.0 and self.t0 < max_days:
            dn = atm.atmosphere(h)
            dp = coeff * r * dn
            p = max(1.0, p - dp)
            self.t0 += self.dt
            r = (gm_4pi2 * p * p) ** (1.0 / 3.0)
            h = (r - self.re) / 1000.0
            step += 1
            if step % 10 == 0 or h <= 100.0:
                self.history_days.append(self.t0)
                self.history_alt.append(max(100.0, h))
        self.sat_height, self.r, self.p = h, r, p
        return round(self.t0, 2)

    def density_lifetime(self, dn, max_days: float = 36500.0) -> float:
        """Compute lifetime (days) for a constant atmospheric density dn (kg/m^3)."""
        self._reset()
        h = self.sat_height
        r = self.r
        p = self.p
        coeff = 3.0 * pi * (self.sat_area / self.sat_mass) * self.d9 * float(dn)
        gm_4pi2 = (self.ge * self.me) / (4.0 * pi * pi)
        step = 0
        while h > 100.0 and self.t0 < max_days:
            dp = coeff * r
            p = max(1.0, p - dp)
            self.t0 += self.dt
            r = (gm_4pi2 * p * p) ** (1.0 / 3.0)
            h = (r - self.re) / 1000.0
            step += 1
            if step % 10 == 0 or h <= 100.0:
                self.history_days.append(self.t0)
                self.history_alt.append(max(100.0, h))
        self.sat_height, self.r, self.p = h, r, p
        return round(self.t0, 2)

    def calculate_drag(self, F10_7=None, velocity=7500.0, SSN=None, Density=None, C_d=2.2):
        if F10_7 is not None:
            rho = 3.0e-12 * np.exp(-(self.sat_height * 1e3 - 400e3) / 60e3) * (1.0 + 0.001 * F10_7)
        elif SSN is not None:
            f107 = 63.7 + 0.728 * SSN + 0.00009 * SSN ** 2
            rho = 3.0e-12 * np.exp(-(self.sat_height * 1e3 - 400e3) / 60e3) * (1.0 + 0.001 * f107)
        else:
            rho = Density if Density is not None else Atmosphere().atmosphere(self.sat_height)
        return 0.5 * rho * (velocity ** 2) * C_d * self.sat_area


class RK_ODE:
    """Fast 4th-order Runge-Kutta integrator supporting direct callables (no slow eval)."""

    def __init__(self, func):
        self.func = func

    def od2_rungeKutta(self, t, r0, v0, dt):
        f = self.func
        dv1 = dt * f(t, r0, v0)
        dr1 = dt * v0
        dv2 = dt * f(t + 0.5 * dt, r0 + 0.5 * dr1, v0 + 0.5 * dv1)
        dr2 = dt * (v0 + 0.5 * dv1)
        dv3 = dt * f(t + 0.5 * dt, r0 + 0.5 * dr2, v0 + 0.5 * dv2)
        dr3 = dt * (v0 + 0.5 * dv2)
        dv4 = dt * f(t + dt, r0 + dr3, v0 + dv3)
        dr4 = dt * (v0 + dv3)
        r = r0 + (dr1 + 2.0 * dr2 + 2.0 * dr3 + dr4) / 6.0
        v = v0 + (dv1 + 2.0 * dv2 + 2.0 * dv3 + dv4) / 6.0
        return r, v


class Atmosphere:
    """Standard exponential atmosphere model and RK4 drag orbit propagation."""

    @staticmethod
    def atmosphere(z: float) -> float:
        if z >= 1000.0:
            return _ATM_RHO[-1] * exp(-(z - 1000.0) / _ATM_SH[-1])
        if z <= 0.0:
            return _ATM_RHO[0]
        idx = bisect_right(_ATM_H, z) - 1
        idx = max(0, min(idx, len(_ATM_H) - 1))
        return _ATM_RHO[idx] * exp(-(z - _ATM_H[idx]) / _ATM_SH[idx])

    def drag_coefficient(self, R, V, area, mass, C_D):
        R_arr = np.asarray(R, dtype=np.float64)
        V_arr = np.asarray(V, dtype=np.float64)
        wE = np.array([0.0, 0.0, 7.2921159e-5], dtype=np.float64)
        r_norm = float(np.linalg.norm(R_arr))
        alt = r_norm - Re
        den = self.atmosphere(alt)
        v_rel = V_arr - np.cross(wE, R_arr)
        v_rel_mag = float(np.linalg.norm(v_rel))
        if v_rel_mag < 1e-12:
            return np.zeros(3, dtype=np.float64)
        # Acceleration in km/s^2 (den kg/m^3, area m^2, mass kg, v_rel km/s -> *1e3)
        accel_mag = -0.5 * (C_D * area * den / mass) * (v_rel_mag ** 2) * 1000.0
        return (accel_mag / v_rel_mag) * v_rel

    def coe_drag(
        self,
        R=None,
        V=None,
        rA=None,
        rP=None,
        i=0,
        w=0,
        RA=0,
        TA=0,
        t=0,
        dt=30,
        area=pi / 4,
        mass=100,
        C_D=2.2,
        max_steps=50000,
    ):
        if R is None and V is None:
            e = abs(rA - rP) / (rA + rP)
            a = (rP + rA) / 2.0
            h = sqrt(mu * a * max(1e-12, 1.0 - e * e))
            R, V = Orbit.sv_from_coe(h, e, RA, i, w, TA)

        R_vec = np.asarray(R, dtype=np.float64)
        V_vec = np.asarray(V, dtype=np.float64)

        def accel(_t, r_cur, v_cur):
            r_mag = float(np.linalg.norm(r_cur))
            grav = -mu * r_cur / (r_mag ** 3)
            drag = self.drag_coefficient(r_cur, v_cur, area, mass, C_D)
            return grav + drag

        integrator = RK_ODE(accel)
        r_hist, theta_hist, R_hist, V_hist = [], [], [], []
        step = 0
        while float(np.linalg.norm(R_vec)) > Re + 100.0 and step < max_steps:
            R_vec, V_vec = integrator.od2_rungeKutta(t + step * dt, R_vec, V_vec, dt)
            r_list, v_list = R_vec.tolist(), V_vec.tolist()
            r_hist.append(float(np.linalg.norm(R_vec)))
            theta_hist.append(Orbit.coe_from_sv(r_list, v_list)[11])
            R_hist.append(r_list)
            V_hist.append(v_list)
            step += 1

        total_time = step * dt
        return r_hist, theta_hist, R_hist, V_hist, total_time

    @staticmethod
    def rarp_drag(rlist, vlist, nrlist):
        apogee, perigee = [], []
        for rv, vv, rmag in zip(rlist, vlist, nrlist):
            ta = Orbit.coe_from_sv(rv, vv)[11]
            if 179.0 < ta < 181.0:
                apogee.append(rmag)
            elif 0.0 < ta < 2.0:
                perigee.append(rmag)
        apogee.sort(reverse=True)
        perigee.sort(reverse=True)
        min_len = min(len(apogee), len(perigee))
        if min_len > 0:
            apogee = apogee[-min_len:]
            perigee = perigee[-min_len:]
        return [apogee, perigee]
