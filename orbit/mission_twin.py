"""Coupled Mission Digital Twin: Solar Activity -> NRLMSISE-00 Atmosphere -> Full-Force Orbit RK4(5)."""

from __future__ import annotations

import datetime
import math

import atmosphere.recommendation
from methods.constants import mu
from methods.msise.msise00 import gtd7
from methods.msise.msise00_class import ap_array, nrlmsise_flags, nrlmsise_input, nrlmsise_output
from orbit.perturbation import WGS84_A, propagate_full_force_model

G0_KM_S2 = 9.80665e-3


def run_mission_digital_twin(
    a_km: float,
    e: float,
    incl_deg: float,
    raan_deg: float,
    argp_deg: float,
    ta_deg: float,
    area_m2: float = 1.0,
    mass_kg: float = 100.0,
    isp_s: float = 310.0,
    duration_days: float = 10.0,
    max_j: int = 6,
    f107: float = 150.0,
    ap: float = 15.0,
    epoch_dt: datetime.datetime | None = None,
) -> dict:
    """Execute end-to-end coupled Solar -> Atmosphere (NRLMSISE-00) -> Orbit (J2-J6+Drag+SRP+3rd-Body)."""
    epoch = epoch_dt or datetime.datetime.now(datetime.timezone.utc)
    if epoch.tzinfo is None:
        epoch = epoch.replace(tzinfo=datetime.timezone.utc)

    mean_alt = max(100.0, float(a_km) - WGS84_A)

    # 1. Solar Environment Assessment
    if f107 > 160.0:
        solar_regime = "Solar Maximum (Severe EUV Thermospheric Heating)"
    elif f107 > 105.0:
        solar_regime = "Moderate Solar Activity"
    else:
        solar_regime = "Solar Minimum (Low Thermospheric Drag)"

    # 2. NRLMSISE-00 Upper-Atmosphere Point Evaluation (12:00 LST equatorial mean)
    flags = nrlmsise_flags()
    flags.switches[0] = 0
    for idx in range(1, 24):
        flags.switches[idx] = 1
    aph = ap_array()
    for k in range(7):
        aph.a[k] = float(ap)
    inp = nrlmsise_input()
    inp.doy = epoch.timetuple().tm_yday
    inp.sec = 43200.0
    inp.alt = min(1000.0, mean_alt)
    inp.g_lat = 0.0
    inp.g_long = 0.0
    inp.lst = 12.0
    inp.f107A = float(f107)
    inp.f107 = float(f107)
    inp.ap = float(ap)
    inp.ap_a = aph
    out = nrlmsise_output()
    gtd7(inp, flags, out)

    rho_g_cm3 = float(out.d[5])
    ao_num_cm3 = float(out.d[1])
    temp_k = float(out.t[1])

    # Integrated RAM Atomic Oxygen fluence & Kapton erosion via physically exact recommendation engine
    ao_report = atmosphere.recommendation.aoRisk(ao_num_cm3, mean_alt, area_m2, mass_kg)

    # 3. Coupled Full-Force Orbit Propagation (WGS-84 + J2-J6 + NRLMSISE-00 Drag + SRP + Sun/Moon)
    orb = propagate_full_force_model(
        a_km=a_km,
        e=e,
        incl_deg=incl_deg,
        raan_deg=raan_deg,
        argp_deg=argp_deg,
        ta_deg=ta_deg,
        area_m2=area_m2,
        mass_kg=mass_kg,
        duration_days=duration_days,
        max_j=max_j,
        include_drag=True,
        use_nrlmsise=True,
        include_srp=True,
        include_third_body=True,
        f107=f107,
        ap=ap,
        epoch_dt=epoch,
    )

    # 4. Annual Station-Keeping Drag Make-Up Δv & Propellant Budget
    sim_days = max(1e-3, orb["days"][-1])
    da_loss_km = max(0.0, orb["sma"][0] - orb["sma"][-1])
    da_per_yr_km = da_loss_km * (365.25 / sim_days)
    v_circ_km_s = math.sqrt(mu / max(WGS84_A + 100.0, float(a_km)))
    # Vis-viva drag make-up: dv ≈ 0.5 * v * (da / a)
    dv_makeup_km_s_yr = 0.5 * v_circ_km_s * (da_per_yr_km / max(WGS84_A, float(a_km)))
    ve_km_s = max(0.1, float(isp_s) * G0_KM_S2)
    prop_yr_kg = float(mass_kg) * (1.0 - math.exp(-dv_makeup_km_s_yr / ve_km_s))

    combined_report = (
        f"=================================================\n"
        f"  COUPLED MISSION DIGITAL TWIN (SOLAR→ATM→ORBIT)\n"
        f"=================================================\n"
        f"[1] SOLAR SPACE-WEATHER DRIVER\n"
        f"    Epoch UTC: {epoch.strftime('%Y-%m-%d %H:%M')} | F10.7={f107:.1f} sfu | Ap={ap:.1f}\n"
        f"    Regime:    {solar_regime}\n\n"
        f"[2] NRLMSISE-00 THERMOSPHERE ({mean_alt:.1f} km)\n"
        f"    Density:   {rho_g_cm3:.3e} g/cm³ | Temp: {temp_k:.1f} K | AO: {ao_num_cm3:.3e} cm⁻³\n"
        f"{ao_report}\n\n"
        f"[3] COUPLED ORBIT PROPAGATION (ADAPTIVE RK45 • FULL FORCE)\n"
        f"{orb['report']}\n"
        f"[4] ANNUAL STATION-KEEPING & PROPELLANT BUDGET\n"
        f"    SMA Decay Rate:          {da_per_yr_km:.2f} km/yr\n"
        f"    Drag Make-Up Δv/yr:      {dv_makeup_km_s_yr * 1000.0:.2f} m/s/yr\n"
        f"    Est. Propellant/yr:      {prop_yr_kg:.3f} kg/yr (Isp={isp_s:.0f} s, m0={mass_kg:.1f} kg)\n"
    )

    orb["mode"] = f"Mission Digital Twin (F10.7={f107:.0f}, Full J2–J{max_j} + Drag + SRP + 3rd-Body)"
    orb["summary"] = (
        f"Mission Twin: Δa={-(orb['sma'][0] - orb['sma'][-1]):+.2f} km/{sim_days:.1f}d | "
        f"SK Δv={dv_makeup_km_s_yr * 1000.0:.1f} m/s/yr | Prop={prop_yr_kg:.2f} kg/yr"
    )
    orb["report"] = combined_report
    orb["dv_makeup_m_s_yr"] = dv_makeup_km_s_yr * 1000.0
    orb["prop_yr_kg"] = prop_yr_kg
    return orb
