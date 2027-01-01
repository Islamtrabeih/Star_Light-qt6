from math import sqrt


def aoRisk(ao_density, height, area_m2, mass_kg):
    """
    Assess atomic oxygen exposure risk for a satellite.
    Parameters:
        ao_density (float): Atomic oxygen flux in atoms/cm²/day
        area_m2 (float): Satellite exposed surface area in m²
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, total AO atoms/day, exposure index, and recommendation
    """
    # Calculte flusx assuming circular orbit
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    ao_flux = velocity * ao_density
    # Convert area to cm²
    area_cm2 = area_m2 * 1e4
    # Total AO atoms impacting the satellite per day
    total_ao_atoms_per_s = ao_flux * area_cm2
    # Exposure index: AO atoms per kg per day
    exposure_index = total_ao_atoms_per_s / mass_kg
    # Risk classification based on flux
    if ao_flux < 1e14:
        level = "Low"
        recommendation = "No special action required. Standard materials acceptable."
    elif ao_flux < 1e15:
        level = "Moderate"
        recommendation = (
            "Use AO-resistant materials (e.g., SiO₂-coated Kapton). "
            "Monitor degradation over mission lifetime.")
    else:
        level = "High"
        recommendation = (
            "High AO degradation risk. Use AO shielding (e.g., Teflon, aluminum mesh). "
            "Avoid long-duration exposure in high AO regions (e.g., low LEO).")
    return f'''
        AO Flux Level: {level},\n
        Mean AO Density (atoms/cm³): {ao_density},\n
        AO Flux (atoms/cm²/s): {ao_flux:.2e},\n
        Total AO Atoms per Second: {total_ao_atoms_per_s:.2e},\n
        Exposure Index (atoms/kg/day): {exposure_index:.2e}",\n
        Recommendation: {recommendation}'''


def dnRisk(atm_density_g_cm3, height, area_m2, mass_kg):
    """
    Assess risk based on atmospheric density and satellite specs.
    Parameters:
        atm_density_g_cm3 (float): Atmospheric density in g/cm³
        area_m2 (float): Satellite frontal area in m²
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, exposure index, and recommendations
    """
    # Compute exposure index
    exposure_index = (atm_density_g_cm3 * area_m2) / mass_kg
    # Risk classification based on atmospheric density
    if atm_density_g_cm3 < 1e-13:
        level = "Low"
        recommendation = (
            "Drag is negligible. Orbit decay is minimal.\n"
            "Standard station-keeping and attitude control are sufficient.\n"
            "Long orbital lifetime expected (>10 years).")
    elif atm_density_g_cm3 < 1e-11:
        level = "Moderate"
        recommendation = (
            "Moderate drag present. Plan for:\n"
            "- Periodic orbit correction (especially <600 km).\n"
            "- Monitor attitude drift and fuel usage.\n"
            "- Expected lifetime: several years (3–10), depending on altitude.")
    else:
        level = "High"
        recommendation = (
            "High drag environment. Strongly recommend:\n"
            "- Active drag compensation (e.g., propulsion).\n"
            "- Streamlined design to reduce cross-sectional area.\n"
            "- Mission lifetime could be short (<1–2 years) without intervention.\n"
            "- Consider raising orbit if possible.")
    return f'''
        Atmospheric Density Level: {level},\n
        Atmospheric Density (g/cm³): {atm_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation}'''


def TRisk(temp_k, height, area_m2, mass_kg):
    """
    Assess satellite thermal risk based on ambient temperature (K),
    area (m²), and mass (kg), with practical recommendations.
    Parameters:
        temp_k (float): Temperature in Kelvin
        area_m2 (float): Satellite exposed surface area
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Thermal risk level, temperature, exposure index, and recommendation
    """
    # Exposure index (optional): area-to-mass ratio influences thermal response
    exposure_index = area_m2 / mass_kg  # m²/kg
    # Risk classification and recommendations
    if temp_k < 200:
        level = "Low Temperature Risk"
        recommendation = (
            "Temperature is critically low.\n"
            "- Use multi-layer insulation (MLI) and heaters.\n"
            "- Protect batteries and electronics from freezing.\n"
            "- Avoid long eclipse durations if possible.")
    elif temp_k <= 320:
        level = "Nominal Thermal Environment"
        recommendation = (
            "Temperature is within typical operational bounds.\n"
            "- Standard thermal design sufficient (MLI, radiators).\n"
            "- Ensure proper thermal balance and component placement.")
    else:
        level = "High Temperature Risk"
        recommendation = (
            "Temperature is high. Risk of overheating components.\n"
            "- Use thermal radiators or optical coatings to reject heat.\n"
            "- Avoid sun-facing exposure where possible.\n"
            "- Evaluate component temperature limits and de-rate electronics.")
    return f'''
        Thermal Environment Level: {level},\n
        Temperature (K): {temp_k:.1f},\n
        Exposure Index (m²/kg): {exposure_index:.2f},\n
        Recommendation: {recommendation}'''


def o2Risk(o2_density, height, area_m2, mass_kg):
    """
    Assess spacecraft risk from molecular oxygen (O₂) exposure.
    Parameters:
        Flux (float): O₂ flux in atom/cm³
        area_m2 (float): Satellite exposed surface area (m²)
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, O₂ exposure index, and recommendations
    """
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    flux = velocity * o2_density
    molecularmass = 31.998
    o2_density_g_cm3 = flux * molecularmass * 1.660539e-24
    # Exposure index = O2 density × area / mass (g·m²/kg·cm³)
    exposure_index = (o2_density_g_cm3 * area_m2) / mass_kg
    # Risk classification
    if o2_density_g_cm3 < 1e-13:
        level = "Low"
        recommendation = (
            "O₂ exposure is negligible.\n"
            "- Standard materials acceptable.\n"
            "- No special oxidation protection needed.")
    elif o2_density_g_cm3 < 1e-11:
        level = "Moderate"
        recommendation = (
            "Moderate O₂ exposure.\n"
            "- Use oxidation-resistant coatings (e.g., SiO₂ over polyimides).\n"
            "- Avoid bare metals or unprotected polymers.\n"
            "- Monitor exposure duration in orbit.")
    else:
        level = "High"
        recommendation = (
            "High O₂ exposure.\n"
            "- Use oxidation-resistant materials and protective layers.\n"
            "- Avoid long-term exposure of sensitive surfaces.\n"
            "- Consider shielding or orbital adjustments to reduce O₂ interaction.")
    return f'''
        O₂ Exposure Level: {level},\n
        O₂ Density (g/cm³): {o2_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation}'''


def anRisk(an_density, height, area_m2, mass_kg):
    """
    Assess spacecraft risk from atomic nitrogen exposure.
    Parameters:
        n_density_g_cm3 (float): Atomic nitrogen density in g/cm³
        area_m2 (float): Exposed surface area in m²
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, exposure index, and recommendations
    """
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    flux = velocity * an_density
    molecularmass = 14.007
    n_density_g_cm3 = flux * molecularmass * 1.660539e-24
    # Exposure index = N density × area / mass
    exposure_index = (n_density_g_cm3 * area_m2) / mass_kg
    # Risk classification and recommendations
    if n_density_g_cm3 < 1e-14:
        level = "Low"
        recommendation = (
            "Atomic nitrogen exposure is negligible.\n"
            "- Standard materials are acceptable.\n"
            "- No special surface treatment needed.")
    elif n_density_g_cm3 < 1e-12:
        level = "Moderate"
        recommendation = (
            "Moderate atomic nitrogen exposure.\n"
            "- Use nitrogen-resistant coatings where possible (e.g., SiO₂).\n"
            "- Avoid unprotected carbon-based layers (e.g., DLC).\n"
            "- Monitor degradation over time for long missions.")
    else:
        level = "High"
        recommendation = (
            "High atomic nitrogen exposure.\n"
            "- Use materials and coatings resistant to chemical erosion.\n"
            "- Protect sensitive optical or carbon-based surfaces.\n"
            "- Consider multi-layer barriers or mission profile adjustments.")
    return f'''
        Atomic Nitrogen Risk Level: {level},\n
        Atomic N Density (g/cm³): {n_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation}'''


def n2Risk(n2_density, height, area_m2, mass_kg):
    """
    Assess spacecraft risk from molecular nitrogen (N₂) exposure.
    Parameters:
        n2_density_g_cm3 (float): N₂ density in g/cm³
        area_m2 (float): Satellite exposed surface area (m²)
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, exposure index, and recommendations
    """
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    flux = velocity * n2_density
    molecularmass = 28.014
    n2_density_g_cm3 = flux * molecularmass * 1.660539e-24
    # Exposure index = N2 density × area / mass
    exposure_index = (n2_density_g_cm3 * area_m2) / mass_kg
    # Risk classification and recommendations
    if n2_density_g_cm3 < 1e-13:
        level = "Low"
        recommendation = (
            "Molecular nitrogen exposure is minimal.\n"
            "- Drag and thermal effects are negligible.\n"
            "- No specific material or design concerns.")
    elif n2_density_g_cm3 < 1e-11:
        level = "Moderate"
        recommendation = (
            "Moderate N₂ exposure (typical for LEO 500–700 km).\n"
            "- Plan for gradual drag effects and orbital decay.\n"
            "- Use durable materials for long-term missions.\n"
            "- Standard thermal design and coatings are sufficient.")
    else:
        level = "High"
        recommendation = (
            "High molecular nitrogen exposure (e.g., <400 km or re-entry).\n"
            "- Expect significant drag and mechanical erosion.\n"
            "- Consider active drag compensation or orbital raising.\n"
            "- Use robust materials resistant to sputtering or erosion.")
    return f'''
        Molecular N₂ Risk Level: {level},\n
        N₂ Density (g/cm³): {n2_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation}'''


def heRisk(he_density, height, area_m2, mass_kg):
    """
    Assess spacecraft risk from helium exposure.
    Parameters:
        he_density_g_cm3 (float): Helium density in g/cm³
        area_m2 (float): Satellite exposed surface area (m²)
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, exposure index, and recommendations
    """
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    flux = velocity * he_density
    molecularmass = 4.00026
    he_density_g_cm3 = flux * molecularmass * 1.660539e-24
    # Exposure index = He density × area / mass
    exposure_index = (he_density_g_cm3 * area_m2) / mass_kg
    # Risk classification and recommendations
    if he_density_g_cm3 < 1e-14:
        level = "Low"
        recommendation = (
            "Helium exposure is negligible.\n"
            "- No significant mechanical or chemical effects expected.\n"
            "- Standard satellite materials and design suffice.")
    elif he_density_g_cm3 < 1e-12:
        level = "Moderate"
        recommendation = (
            "Moderate helium exposure.\n"
            "- Minor contribution to drag and sputtering.\n"
            "- Consider impact on mission lifetime and surface integrity.")
    else:
        level = "High"
        recommendation = (
            "High helium exposure.\n"
            "- Potential drag and physical erosion concerns.\n"
            "- Use erosion-resistant coatings for sensitive surfaces.\n"
            "- Plan for possible orbital decay.")
    return f'''
        Helium Risk Level: {level},\n
        Helium Density (g/cm³): {he_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation}'''


def hRisk(h_density, height, area_m2, mass_kg):
    """
    Assess spacecraft risk from hydrogen exposure.
    Parameters:
        h_density_g_cm3 (float): Hydrogen density in g/cm³
        area_m2 (float): Satellite exposed surface area (m²)
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, exposure index, and recommendations
    """
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    flux = velocity * h_density
    molecularmass = 2.016
    h_density_g_cm3 = flux * molecularmass * 1.660539e-24
    exposure_index = (h_density_g_cm3 * area_m2) / mass_kg
    if h_density_g_cm3 < 1e-14:
        level = "Low"
        recommendation = (
            "Hydrogen exposure is negligible.\n"
            "- No significant drag or material impact expected.\n"
            "- Standard satellite materials and design suffice.")
    elif h_density_g_cm3 < 1e-12:
        level = "Moderate"
        recommendation = (
            "Moderate hydrogen exposure.\n"
            "- Minor drag effects possible.\n"
            "- Monitor sensitive polymer or organic materials for degradation.")
    else:
        level = "High"
        recommendation = (
            "High hydrogen exposure.\n"
            "- Potential material embrittlement or erosion.\n"
            "- Use hydrogen-resistant coatings.\n"
            "- Consider mission profile adjustments to limit exposure.")
    return f'''
        Hydrogen Risk Level: {level},\n
        Hydrogen Density (g/cm³): {h_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation}'''


def arRisk(ar_density, height, area_m2, mass_kg):
    """
    Assess spacecraft risk from argon exposure.
    Parameters:
        ar_density_g_cm3 (float): Argon density in g/cm³
        area_m2 (float): Satellite exposed surface area (m²)
        mass_kg (float): Satellite mass in kg
    Returns:
        dict: Risk level, exposure index, and recommendations
    """
    velocity = sqrt((3.986*1e14)/((6371+height)*1e3))*100 # cm/s
    flux = velocity * ar_density
    molecularmass = 39.948
    ar_density_g_cm3 = flux * molecularmass * 1.660539e-24
    exposure_index = (ar_density_g_cm3 * area_m2) / mass_kg
    if ar_density_g_cm3 < 1e-14:
        level = "Low"
        recommendation = (
            "Argon exposure is negligible.\n"
            "- No chemical or mechanical concerns.\n"
            "- Standard design practices suffice.")
    elif ar_density_g_cm3 < 1e-12:
        level = "Moderate"
        recommendation = (
            "Moderate argon exposure.\n"
            "- Minor drag and physical sputtering possible.\n"
            "- Consider material durability for long missions.")
    else:
        level = "High"
        recommendation = (
            "High argon exposure.\n"
            "- Expect drag and possible surface erosion.\n"
            "- Use erosion-resistant materials for sensitive surfaces.")
    return f'''
        Argon Risk Level: {level},\n
        Argon Density (g/cm³): {ar_density_g_cm3:.2e},\n
        Exposure Index (g·m²/kg·cm³): {exposure_index:.2e},\n
        Recommendation: {recommendation} '''

