"""Orbital visualization module using PyQtGraph."""

from __future__ import annotations

from orbit.groundtrack import GroundTrack
from orbit.lifetime import Atmosphere
from orbit.orbit import Orbit


class Visual:
    """Plot satellite groundtracks, live propagation, and orbital drag using PyQtGraph."""

    @staticmethod
    def orbitTrace(
        date,
        r=None,
        v=None,
        rP=None,
        rA=None,
        Wo=0,
        TAo=0,
        wpo=0,
        incl=0,
        n_periods=2,
        curve_d=10,
        out="widget",
        mode="2D",
        dark=False,
    ):
        assert out in ("widget", "instant", "png"), "out must be one of ['widget', 'instant', 'png']"
        trace = GroundTrack()
        if rP is not None and rA is not None:
            x = trace.fromClassic(date, rP, rA, Wo, TAo, wpo, incl, n_periods, curve_d)
        elif r is not None and v is not None:
            x = trace.fromRV(date, r, v, n_periods, curve_d)
        else:
            raise ValueError("Provide either (rP, rA) or (r, v).")

        from methods.plot import Plot

        coordinates = x["coordinates"]
        period_min = x["period"] / 60.0
        return Plot.orbit(
            coordinates,
            out=out,
            mode=mode,
            dark=dark,
            title=f"Orbit Groundtrack — Period: {period_min:.1f} min ({x['period']:.0f} s)",
            color="orange",
            b_color="#0E1218",
            name=f"orbit_{int(x['period'])}_{n_periods}",
            altitude=x.get("altitude"),
        )

    @staticmethod
    def orbitMonitoring(
        date,
        r=None,
        v=None,
        rP=None,
        rA=None,
        Wo=0,
        TAo=0,
        wpo=0,
        incl=0,
        n_periods=2,
        curve_d=60,
        out="widget",
        mode="2D",
        dark=False,
    ):
        assert out in ("widget", "instant", "png"), "out must be one of ['widget', 'instant', 'png']"
        trace = GroundTrack()
        if rP is not None and rA is not None:
            x = trace.fromClassic(date, rP, rA, Wo, TAo, wpo, incl, n_periods, curve_d)
        elif r is not None and v is not None:
            x = trace.fromRV(date, r, v, n_periods, curve_d)
        else:
            raise ValueError("Provide either (rP, rA) or (r, v).")

        from methods.plot import Plot

        period_min = x["period"] / 60.0
        return Plot.propagate(
            x["coordinates"],
            delay=x["delay"],
            out=out,
            mode=mode,
            dark=dark,
            title=f"Live Satellite Propagation — Period: {period_min:.1f} min",
            color="orange",
            b_color="#0E1218",
            name=f"propagate_{int(x['period'])}_{n_periods}",
            altitude=x.get("altitude"),
        )

    @staticmethod
    def orbitDrag(
        r=None,
        v=None,
        rA=None,
        rP=None,
        i=0,
        w=0,
        RA=0,
        TA=0,
        t=0,
        dt=25,
        area=0.7,
        mass=100,
        C_D=2.2,
        out="widget",
        dark=False,
    ):
        from methods.plot import Plot

        atm = Atmosphere()
        if r is not None and v is not None:
            drag = atm.coe_drag(R=r, V=v, t=t, dt=dt, area=area, mass=mass, C_D=C_D)
        else:
            drag = atm.coe_drag(
                rA=rA, rP=rP, i=i, w=w, RA=RA, TA=TA, t=t, dt=dt, area=area, mass=mass, C_D=C_D
            )
        rarp = atm.rarp_drag(drag[2], drag[3], drag[0])
        apogee = f"{rarp[0][0]:.0f}" if rarp[0] else f"{max(drag[0]):.0f}"
        perigee = f"{rarp[1][0]:.0f}" if rarp[1] else f"{min(drag[0]):.0f}"
        return Plot.drag(
            drag,
            rarp,
            out=out,
            dark=dark,
            title=f"{apogee}/{perigee} km Orbit Drag",
            name=f"drag_{apogee}_{perigee}_{area}_{mass}",
        )

    @staticmethod
    def extract_info(R, V):
        assert isinstance(R, list) and len(R) == 3, "Radius vector R must be [x, y, z]"
        assert isinstance(V, list) and len(V) == 3, "Velocity vector V must be [x, y, z]"

        obj = Orbit.coe_from_sv(R, V)
        incl_deg = float(obj[8])
        if abs(incl_deg) < 1e-3 or abs(incl_deg - 180.0) < 1e-3:
            direction = "Equatorial Orbit"
        elif incl_deg < 90.0:
            direction = "Direct (Prograde) Orbit"
        elif abs(incl_deg - 90.0) < 1e-3:
            direction = "Polar Orbit"
        else:
            direction = "Retrograde Orbit"

        s_a, h_m, h_v, e_m, e_v, p_e = obj[0], obj[1], obj[2], obj[3], obj[4], obj[5]
        e_n, m_n, i_n, r_a, a_p, t_a = obj[6], obj[7], obj[8], obj[9], obj[10], obj[11]
        return (
            f"Orbit Type: {direction}\n"
            f"R vector (km): {R}\n"
            f"V vector (km/s): {V}\n"
            f"Semi-major axis (km): {s_a:.3f}\n"
            f"Specific angular momentum |h| (km²/s): {h_m:.3f}\n"
            f"Eccentricity e: {e_m:.6f}\n"
            f"Orbital Period (s): {p_e:.2f} ({p_e / 60.0:.2f} min)\n"
            f"Specific Energy (km²/s²): {e_n:.4f}\n"
            f"Mean Motion (rad/s): {m_n:.6e}\n"
            f"Inclination (deg): {i_n:.3f}\n"
            f"RAAN (deg): {r_a:.3f}\n"
            f"Argument of Perigee (deg): {a_p:.3f}\n"
            f"True Anomaly (deg): {t_a:.3f}\n"
        )
