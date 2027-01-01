"""Fast orbital mechanics utilities (state vectors, classical orbital elements, Kepler solver)."""

from __future__ import annotations

from math import acos, asin, cos, degrees, pi, radians, sin, sqrt
import numpy as np

from methods.mathematics import Operation

# Constants
mu = 398600.4418  # Standard gravitational parameter (km^3/s^2)
J2 = 0.00108263   # Second zonal harmonic
Re = 6378.137     # Earth equatorial radius (km)
we = (2 * pi + 2 * pi / 365.26) / (24 * 3600)  # Earth angular velocity (rad/s)


class Orbit:
    """Classical orbital mechanics conversions and Kepler equation solver."""

    @staticmethod
    def ra_dec_from_r(r):
        """Find right ascension (0..360 deg) and declination (-90..90 deg) from radius vector."""
        r_list = list(r)
        r_norm = Operation.norm(r_list)
        if r_norm == 0:
            return 0.0, 0.0
        l = r_list[0] / r_norm
        m = r_list[1] / r_norm
        n = max(-1.0, min(1.0, r_list[2] / r_norm))
        dec = degrees(asin(n))
        cos_dec = cos(radians(dec))
        if abs(cos_dec) < 1e-12:
            ra = 0.0
        else:
            val = max(-1.0, min(1.0, l / cos_dec))
            ra = degrees(acos(val)) if m > 0 else 360.0 - degrees(acos(val))
        return ra, dec

    @staticmethod
    def coe_from_sv(R, V, grav_mu: float = mu):
        """Compute classical orbital elements from position R (km) and velocity V (km/s).

        Returns: [a, h, H, e, E, period, energy, mean_n, incl_deg, RA_deg, w_deg, TA_deg]
        """
        R = list(R)
        V = list(V)
        eps = 1.0e-10

        r = Operation.norm(R)
        v = Operation.norm(V)
        vr = Operation.dot_product(R, V) / r
        H = Operation.cross_product(R, V)
        h = Operation.norm(H)
        incl = acos(max(-1.0, min(1.0, H[2] / h)))

        N = Operation.cross_product([0.0, 0.0, 1.0], H)
        n = Operation.norm(N)
        if n > eps:
            RA = acos(max(-1.0, min(1.0, N[0] / n)))
            if N[1] < 0:
                RA = 2 * pi - RA
        else:
            RA = 0.0

        c1 = (v * v - grav_mu / r) / grav_mu
        c2 = (r * vr) / grav_mu
        E = [c1 * R[i] - c2 * V[i] for i in range(3)]
        e = Operation.norm(E)

        if n > eps and e > eps:
            w = acos(max(-1.0, min(1.0, Operation.dot_product(N, E) / (n * e))))
            if E[2] < 0:
                w = 2 * pi - w
        else:
            w = 0.0

        if e > eps:
            TA = acos(max(-1.0, min(1.0, Operation.dot_product(E, R) / (e * r))))
            if vr < 0:
                TA = 2 * pi - TA
        elif n > eps:
            cp = Operation.cross_product(N, R)
            val = max(-1.0, min(1.0, Operation.dot_product(N, R) / (n * r)))
            TA = acos(val) if cp[2] >= 0 else (2 * pi - acos(val))
        else:
            TA = 0.0

        a = (h * h) / grav_mu / max(1e-12, (1.0 - e * e))
        period = 2 * pi * sqrt(abs(a) ** 3 / grav_mu)
        energy = (v * v) / 2.0 - grav_mu / r
        mean_n = 2 * pi / period
        return [
            a, h, H, e, E, period, energy, mean_n,
            degrees(incl), degrees(RA), degrees(w), degrees(TA),
        ]

    @staticmethod
    def sv_from_coe(h, e, RA, incl, w, TA, grav_mu: float = mu):
        """Compute state vectors (R, V) from orbital elements (angles in degrees)."""
        RA_r, incl_r, w_r, TA_r = radians(RA), radians(incl), radians(w), radians(TA)
        factor_r = (h * h / grav_mu) / (1.0 + e * cos(TA_r))
        rp = [factor_r * cos(TA_r), factor_r * sin(TA_r), 0.0]
        vp = [-(grav_mu / h) * sin(TA_r), (grav_mu / h) * (e + cos(TA_r)), 0.0]

        R3_W = [[cos(RA_r), sin(RA_r), 0.0], [-sin(RA_r), cos(RA_r), 0.0], [0.0, 0.0, 1.0]]
        R3_w = [[cos(w_r), sin(w_r), 0.0], [-sin(w_r), cos(w_r), 0.0], [0.0, 0.0, 1.0]]
        R3_i = [[1.0, 0.0, 0.0], [0.0, cos(incl_r), sin(incl_r)], [0.0, -sin(incl_r), cos(incl_r)]]

        Q_pI = Operation.matrix_product(R3_w, R3_i)
        Q_pX = Operation.matrix_product(Q_pI, R3_W)
        r = [sum(a * b for a, b in zip(rp, col)) for col in zip(*Q_pX)]
        v = [sum(a * b for a, b in zip(vp, col)) for col in zip(*Q_pX)]
        return r, v

    @staticmethod
    def kepler_E(e: float, M: float) -> float:
        """Solve Kepler's equation E - e*sin(E) = M via Newton-Raphson."""
        M_mod = M % (2 * pi)
        E = M_mod + e / 2.0 if M_mod < pi else M_mod - e / 2.0
        for _ in range(30):
            ratio = (E - e * sin(E) - M_mod) / (1.0 - e * cos(E))
            E -= ratio
            if abs(ratio) <= 1.0e-9:
                break
        return E

    @staticmethod
    def kepler_E_vec(e: float, M: np.ndarray) -> np.ndarray:
        """Vectorized Newton-Raphson solver for Kepler's equation."""
        M_arr = np.asarray(M, dtype=np.float64) % (2.0 * np.pi)
        E = np.where(M_arr < np.pi, M_arr + e * 0.5, M_arr - e * 0.5)
        for _ in range(15):
            f = E - e * np.sin(E) - M_arr
            fp = 1.0 - e * np.cos(E)
            delta = f / fp
            E -= delta
            if np.max(np.abs(delta)) < 1.0e-9:
                break
        return E
