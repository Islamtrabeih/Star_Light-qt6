"""Fast orbital debris lookup and PyQtGraph proximity visualization (no Plotly/Pandas required)."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache

from methods.load import Data
from orbit.groundtrack import GroundTrack


@lru_cache(maxsize=1)
def _load_debris_catalog() -> list[dict]:
    """Load and parse data/Debris.csv once into structured records."""
    rows = Data("data/Debris.csv").loadfile()
    records = []
    for row in rows[1:]:
        if len(row) < 24:
            continue
        try:
            records.append({
                "name": f"{row[1]} ({row[2]})",
                "mean_motion": float(row[4]),
                "ecc": float(row[5]),
                "incl": float(row[6]),
                "raan": float(row[7]),
                "argp": float(row[8]),
                "sma": float(row[18]),
                "period": float(row[19]),
                "apogee": float(row[20]) + 6378.0,
                "perigee": float(row[21]) + 6378.0,
                "size": row[23],
            })
        except (ValueError, IndexError):
            continue
    return records


class Debris:
    """Finds and plots orbital debris near a satellite's semi-major axis."""

    @staticmethod
    def _nearby_debris(rP: float, rA: float, tolerance_km: float = 5.0) -> list[dict]:
        a = (rA + rP) / 2.0
        low, high = a - tolerance_km, a + tolerance_km
        return [rec for rec in _load_debris_catalog() if low <= rec["sma"] <= high]

    @staticmethod
    def deb_plot(
        rP,
        rA,
        Wo,
        TAo,
        wpo,
        incl,
        n_periods,
        curve_d,
        out="widget",
        mode="2D",
        dark=False,
        date=None,
    ):
        assert curve_d >= 10, "Resolution (dpi) must be at least 10"
        assert out in ("widget", "instant", "png"), "out must be one of ['widget', 'instant', 'png']"

        ref_date = date or datetime.now()
        gt = GroundTrack()

        nearby = Debris._nearby_debris(rP, rA, tolerance_km=5.0)
        # Cap plotted debris tracks to 25 for crisp readability while keeping full count in title
        debris_tracks = []
        for rec in nearby[:25]:
            tr = gt.fromClassic(
                ref_date,
                rec["perigee"],
                rec["apogee"],
                rec["raan"],
                TAo,
                rec["argp"],
                rec["incl"],
                n_periods,
                curve_d,
            )
            debris_tracks.append({
                "name": rec["name"],
                "lon": tr["coordinates"][0],
                "lat": tr["coordinates"][1],
                "alt": tr["altitude"],
            })

        from methods.plot import Plot

        sat = gt.fromClassic(ref_date, rP, rA, Wo, TAo, wpo, incl, n_periods, curve_d)
        title = f"Debris Proximity Map ({len(nearby)} objects within ±5 km SMA)"
        return Plot.debris(
            sat["coordinates"],
            debris_tracks,
            out=out,
            mode=mode,
            dark=dark,
            title=title,
            name=f"debris_{int((rA + rP) / 2)}",
            sat_alt=sat["altitude"],
        )

    @staticmethod
    def deb_info(rP, rA):
        nearby = Debris._nearby_debris(rP, rA, tolerance_km=5.0)
        summary = f"There are {len(nearby)} debris objects in collision range (±5 km SMA) with the satellite."
        details = [
            (
                f"\n {rec['name']}\n"
                f"   Size = {rec['size']}\n"
                f"   Semi-major axis = {rec['sma']:.2f} km\n"
                f"   Period = {rec['period']:.2f} minutes\n"
                f"   Apogee = {rec['apogee']:.2f} km\n"
                f"   Perigee = {rec['perigee']:.2f} km\n"
                f"   Inclination = {rec['incl']:.3f} deg\n"
                f"   Eccentricity = {rec['ecc']:.6f}\n"
                f"   Mean Motion = {rec['mean_motion']:.4f} rev/day\n"
            )
            for rec in nearby
        ]
        return summary, details
