"""Physically rigorous spacecraft upper-atmosphere exposure & risk assessment.

Separates true species mass density (g/cm^3) from orbital RAM mass flux (g/cm^2/s)
and computes integrated 1-year RAM atomic/molecular fluence (particles/cm^2/yr).
"""

from __future__ import annotations

from math import sqrt

AMU_G = 1.66053906660e-24  # Atomic mass unit in grams
SEC_PER_YEAR = 365.25 * 86400.0
MU_EARTH_M3_S2 = 3.986004418e14
RE_M = 6378137.0


def _orbital_speed_cm_s(height_km: float) -> float:
    return sqrt(MU_EARTH_M3_S2 / (RE_M + float(height_km) * 1000.0)) * 100.0


def aoRisk(ao_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    """Assess Atomic Oxygen (O) RAM flux, 1-year fluence, and surface erosion risk."""
    velocity = _orbital_speed_cm_s(height)  # cm/s
    ao_flux = velocity * float(ao_density)  # atoms / (cm^2 * s)
    annual_fluence = ao_flux * SEC_PER_YEAR  # atoms / cm^2 / yr
    area_cm2 = float(area_m2) * 1e4
    total_ao_per_s = ao_flux * area_cm2
    exposure_index = (total_ao_per_s * 86400.0) / max(1e-6, float(mass_kg))
    # Approximate Kapton erosion depth (~3.0e-24 cm^3/atom -> micrometers/yr)
    kapton_erosion_um_yr = annual_fluence * 3.0e-24 * 1e4

    if ao_flux < 1e13:
        level = "Low"
        recommendation = "Negligible AO erosion. Standard spacecraft polymers and coatings are acceptable."
    elif ao_flux < 1e14:
        level = "Moderate"
        recommendation = (
            "Moderate AO flux. Use SiO₂/Al₂O₃-coated Kapton, Betacloth, or anodized aluminum "
            "on RAM-facing surfaces; monitor thermal-optical property degradation."
        )
    else:
        level = "High"
        recommendation = (
            "Severe RAM AO erosion risk! Avoid bare Kapton/Mylar/silver interconnects; "
            "require protective SiO₂/ITO barrier coatings and verify end-of-life MLI thickness."
        )

    return (
        f"AO Flux Risk Level: {level}\n"
        f"Number Density (atoms/cm³): {ao_density:.3e}\n"
        f"RAM AO Flux (atoms/cm²/s):  {ao_flux:.3e}\n"
        f"1-Year Fluence (atoms/cm²): {annual_fluence:.3e}\n"
        f"Est. Kapton Erosion:        {kapton_erosion_um_yr:.2f} µm/yr\n"
        f"Exposure Index (atoms/kg/d): {exposure_index:.3e}\n"
        f"Recommendation: {recommendation}"
    )


def dnRisk(atm_density_g_cm3: float, height: float, area_m2: float, mass_kg: float) -> str:
    """Assess aerodynamic drag risk from total thermospheric mass density (g/cm³)."""
    rho_kg_m3 = float(atm_density_g_cm3) * 1000.0
    v_m_s = _orbital_speed_cm_s(height) / 100.0
    drag_accel_m_s2 = 0.5 * 2.2 * (float(area_m2) / max(1e-6, float(mass_kg))) * rho_kg_m3 * (v_m_s ** 2)
    bc = float(mass_kg) / max(1e-6, 2.2 * float(area_m2))

    if atm_density_g_cm3 < 1e-15:
        level = "Low"
        recommendation = (
            "Drag is negligible; orbital lifetime typically >10 years.\n"
            "- Standard station-keeping sufficient; plan active EOL deorbit for LEO compliance."
        )
    elif atm_density_g_cm3 < 1e-13:
        level = "Moderate"
        recommendation = (
            "Moderate aerodynamic drag (typical 400–600 km LEO).\n"
            "- Budget periodic drag make-up Δv (especially near solar maximum).\n"
            "- Minimize cross-sectional area in RAM orientation during eclipse."
        )
    else:
        level = "High"
        recommendation = (
            "High drag environment (<400 km VLEO or severe geomagnetic storm).\n"
            "- Active propulsion drag compensation required to sustain orbit.\n"
            "- Streamlined RAM geometry strongly recommended; natural decay <1–2 years."
        )

    return (
        f"Atmospheric Drag Risk: {level}\n"
        f"Mass Density (g/cm³):  {atm_density_g_cm3:.3e} ({rho_kg_m3:.3e} kg/m³)\n"
        f"Ballistic Coeff. Bc:   {bc:.1f} kg/m²\n"
        f"Est. Drag Accel.:      {drag_accel_m_s2:.3e} m/s²\n"
        f"Recommendation:\n{recommendation}"
    )


def TRisk(temp_k: float, height: float, area_m2: float, mass_kg: float) -> str:
    """Assess thermospheric kinetic temperature & thermal-control regime."""
    area_to_mass = float(area_m2) / max(1e-6, float(mass_kg))
    if temp_k < 500.0:
        level = "Cool Thermosphere (Solar Min / Lower Thermosphere)"
        recommendation = (
            "Lower ambient exospheric temperature.\n"
            "- Use MLI blankets and survival heaters for eclipse cold-soak.\n"
            "- Verify Li-ion battery lower temperature limits."
        )
    elif temp_k <= 1100.0:
        level = "Nominal Thermospheric Regime"
        recommendation = (
            "Typical LEO radiative-dominated thermal environment (free-molecular regime).\n"
            "- Standard MLI, optical solar reflectors (OSR), and radiators suffice.\n"
            "- Remember solar/albedo/Earth-IR flux dominates heat load over tenuous gas conduction."
        )
    else:
        level = "Elevated Exospheric Temperature (Solar Maximum)"
        recommendation = (
            "Thermosphere strongly expanded by high EUV/F10.7 heating.\n"
            "- Expect sharply increased atmospheric scale height and drag at altitude.\n"
            "- Ensure radiator margin for high-beta sun-lit orbital seasons."
        )

    return (
        f"Thermospheric Regime:  {level}\n"
        f"Kinetic Temp. (K):     {temp_k:.1f} K\n"
        f"Area-to-Mass Ratio:    {area_to_mass:.4f} m²/kg\n"
        f"Recommendation:\n{recommendation}"
    )


def _species_risk(
    name: str,
    number_density_cm3: float,
    molar_mass_g_mol: float,
    height: float,
    area_m2: float,
    mass_kg: float,
    low_rho: float,
    mod_rho: float,
    low_rec: str,
    mod_rec: str,
    high_rec: str,
) -> str:
    """Exact mass density (g/cm^3), RAM mass flux (g/cm^2/s), and 1-year fluence assessment."""
    n_cm3 = max(0.0, float(number_density_cm3))
    v_cm_s = _orbital_speed_cm_s(height)
    # True species mass density (g/cm^3) = n [cm^-3] * M [g/mol] / N_A
    rho_g_cm3 = n_cm3 * float(molar_mass_g_mol) * AMU_G
    # RAM particle flux [cm^-2 s^-1] and RAM mass flux [g cm^-2 s^-1]
    ram_flux = v_cm_s * n_cm3
    ram_mass_flux = rho_g_cm3 * v_cm_s
    annual_fluence = ram_flux * SEC_PER_YEAR
    exposure_idx = (ram_mass_flux * float(area_m2) * 1e4) / max(1e-6, float(mass_kg))

    if rho_g_cm3 < low_rho:
        level, rec = "Low", low_rec
    elif rho_g_cm3 < mod_rho:
        level, rec = "Moderate", mod_rec
    else:
        level, rec = "High", high_rec

    return (
        f"{name} Exposure Level: {level}\n"
        f"Number Density:        {n_cm3:.3e} cm⁻³\n"
        f"True Mass Density:     {rho_g_cm3:.3e} g/cm³\n"
        f"RAM Mass Flux:         {ram_mass_flux:.3e} g/(cm²·s)\n"
        f"1-Year RAM Fluence:    {annual_fluence:.3e} particles/cm²\n"
        f"Specific Flux Index:   {exposure_idx:.3e} g/(kg·s)\n"
        f"Recommendation:\n{rec}"
    )


def o2Risk(o2_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    return _species_risk(
        "Molecular O₂", o2_density, 31.998, height, area_m2, mass_kg, 1e-16, 1e-14,
        "- O₂ contribution is minimal; standard LEO materials suffice.",
        "- Moderate O₂ density; protect silver/polymer surfaces with SiO₂ coatings.",
        "- High O₂ concentration (low LEO); combine oxidation-resistant barriers with drag planning.",
    )


def anRisk(an_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    return _species_risk(
        "Atomic Nitrogen (N)", an_density, 14.007, height, area_m2, mass_kg, 1e-17, 1e-15,
        "- Atomic nitrogen exposure is negligible; standard coatings acceptable.",
        "- Moderate atomic N; avoid unprotected carbon/optical coatings on RAM faces.",
        "- Elevated atomic N; apply inert ceramic/SiO₂ surface barriers.",
    )


def n2Risk(n2_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    return _species_risk(
        "Molecular N₂", n2_density, 28.014, height, area_m2, mass_kg, 1e-16, 1e-14,
        "- Minimal N₂ drag & sputtering impact.",
        "- Moderate N₂ contribution (lower LEO); factor into drag & aerodynamic torque budget.",
        "- High N₂ mass density (<350 km); expect substantial drag and aerodynamic heating.",
    )


def heRisk(he_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    return _species_risk(
        "Helium (He)", he_density, 4.0026, height, area_m2, mass_kg, 1e-17, 1e-15,
        "- Negligible helium drag; typical of upper LEO/MEO transition.",
        "- Moderate helium layer (600–900 km); dominant drag species at high LEO during solar min.",
        "- High helium partial density; include He contribution in long-term upper-LEO lifetime models.",
    )


def hRisk(h_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    return _species_risk(
        "Hydrogen (H)", h_density, 1.0079, height, area_m2, mass_kg, 1e-18, 1e-16,
        "- Negligible atomic hydrogen impact.",
        "- Moderate exospheric hydrogen (>800 km); minor contribution to very-high-LEO drag.",
        "- Elevated exospheric hydrogen; monitor sensitive optical/organic thin films.",
    )


def arRisk(ar_density: float, height: float, area_m2: float, mass_kg: float) -> str:
    return _species_risk(
        "Argon (Ar)", ar_density, 39.948, height, area_m2, mass_kg, 1e-18, 1e-16,
        "- Negligible argon partial density at this altitude.",
        "- Minor heavy-ion sputtering contribution at lower thermosphere altitudes.",
        "- Elevated heavy-mass argon (very low altitude); protect sensitive optical surfaces.",
    )
