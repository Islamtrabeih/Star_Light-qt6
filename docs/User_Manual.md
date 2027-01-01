<p align="center">
  <img src="../paints/star_Layer.png" alt="Star-Light Banner" width="380" />
</p>

<h1 align="center">Star-Light User Manual</h1>

<p align="center">
  <b>Version 2.0.0</b> &bull; Upper Atmosphere, Space Weather, Astrodynamics, Real-Time TLE Tracking &amp; Astronomical Image Analysis Suite<br/>
  <i>Pure PyQt6 &bull; PyQtGraph &bull; NumPy</i>
</p>

---

## Table of Contents
1. [Installation, Startup & Integrity Verification](#1-installation-startup--integrity-verification)
2. [Earth Atmosphere Module](#2-earth-atmosphere-module)
3. [Solar Activity & Space-Weather Module](#3-solar-activity--space-weather-module)
4. [Orbit Module (3D Globe, Perturbations & Maneuvers)](#4-orbit-module-3d-globe-perturbations--maneuvers)
5. [Live Satellite Real-Time TLE Tracker](#5-live-satellite-real-time-tle-tracker)
6. [Astronomical Image Processing](#6-astronomical-image-processing)
7. [Preferences, PDF Reports & Notifications](#7-preferences-pdf-reports--notifications)
8. [Crash Explanation, Error Diagnostics & Recovery Guide](#8-crash-explanation-error-diagnostics--recovery-guide)

> **In-App & Printable PDF Edition:** Open **Help → User Manual** inside Star-Light or view [`paints/Manual.pdf`](../paints/Manual.pdf).

---

## 1. Installation, Startup & Integrity Verification

Star-Light requires only **3 third-party Python packages** (`PyQt6`, `pyqtgraph`, `numpy`) plus Python 3.10+.

- **Linux / macOS:**
  ```bash
  ./install.sh
  .venv/bin/python main.py
  ```
- **Windows:**
  ```bat
  install.bat
  .venv\Scripts\python main.py
  ```
- **Startup Splash & SHA-256 Integrity Check:** On launch, the theme-matched splash screen verifies project directories and every tracked file against `checksums.json` (SHA-256).
- **Monthly Astronomical Events:** Automatically fetches the current month's celestial events from `seasky.org` with offline caching (`temp/astro_events_cache.json`). Re-open anytime via **Help → Monthly Astronomical Events**.

---

## 2. Earth Atmosphere Module

Computes upper-atmosphere composition from **100 km to 1000 km** via the embedded **NRLMSISE-00** model, historical observations (1965–present), and multi-method time-series forecasting.

![Atmosphere Tab — Annotated UI Walkthrough](../paints/manual/fig1_atmosphere.png)
*Figure 1 — Atmosphere Tab annotated walkthrough (arrows 1–8 highlight every control, forecast curve, overview range slider, and recommendation zone).*

- **Properties:** Density (`g/cm³`), Temperature (`K`), Atomic Oxygen (`O`), Molecular Oxygen (`O₂`), Atomic Nitrogen (`N`), Molecular Nitrogen (`N₂`), Helium (`He`), Hydrogen (`H`), and Argon (`Ar`) with selectable **Local Solar Time (LST)** and **Vertical Altitude Profiles (`Alt Profile`, 100–1000 km)** showing Day/Night diurnal bulge, scale height $H$, and mean molecular mass $\bar{M}$.
- **Forecast Confidence & Validation:** All forecasts display translucent **95% prediction interval bands** alongside holdout **RMSE, MAE, MAPE, and $R^2$** metrics.
- **Satellite Recommendations:** Physically exact species mass density vs. RAM mass flux, 1-year integrated RAM Atomic Oxygen fluence, and estimated Kapton erosion (`µm/yr`).
- **Original vs. Manual CSV:** Select `Manual` to load any CSV file (Column 1 = Date, Column 2+ = Value), configure Seasonality & Steps, and run **Decompose** or **Correlation (ACF / PACF)**.
- **Forecasting Methods (Edit → Preferences):**
  - `T.S.E` — 3-stage vectorized pure-NumPy Holt-Winters optimizer (full vectorized grid + local zoom + scale-invariant Nelder-Mead).
  - `ARIMA` / `SARIMA` — Pure-NumPy autoregressive / seasonal forecasters.
  - `LSTM` — Neural sequence forecaster (PyTorch-accelerated when installed, with a fast built-in vectorized NumPy fallback).
- **Satellite Recommendations:** Choose a spacecraft class (`Femto` to `Large`) to compute drag exposure index, atomic oxygen flux, thermal regime, and material/shielding guidance.

---

## 3. Solar Activity & Space-Weather Module

Forecasts space-weather indices driving thermospheric heating, orbital drag, and spacecraft charging:

- **Metrics:** Sunspot Number (**SSN**), 10.7 cm Radio Flux (**F10.7**), Total Solar **Irradiance** (with inclination projection), and **CME** properties (`Central PA`, `MPA`, `Width`, `20R Speed`, `Linear Speed`).
- **Timelines:** Switch between `monthly` and `daily` resolution in **Edit → Preferences**.
- **Space-Weather Recommendations:** Select a satellite class to generate shielding, solar-array margin, and storm-mitigation guidance tailored to the active metric.
- **Export:** Save tabular results via **File → Save as ... (CSV / TXT)** or generate an embedded PDF report with **Paper**.

---

## 4. Orbit Module (3D Globe, Perturbations & Maneuvers)

![Orbit Tab — Annotated 3D Globe & Controls](../paints/manual/fig2_orbit.png)
*Figure 2 — Orbit Tab annotated walkthrough rendering a 3D orbital groundtrack wrapped around the shaded Blue Marble Earth sphere (`paints/earth.jpg`), alongside orbital parameters and Satellite Class Recommendations.*

- **Groundtrack & Propagate (2D / 3D, Classic COE or R/V):**
  - 2D maps render over `paints/earth.jpg` with antimeridian split handling.
  - 3D renders an interactive, mouse-rotatable shaded Earth sphere (drag to rotate, scroll to zoom).
  - **Propagate** plays real-time `1x` orbital motion (with `10x`, `60x`, `300x` speed warp).
- **Debris Screening:** Identifies cataloged debris objects within `±5 km` of your semi-major axis and displays them in 2D or 3D.
- **Lifetime / Perturbations:**
  - **Drag:** Simplified Standard Atmosphere, Simplified Solar Activity (`F10.7` / `Ap`), or Detailed RK4 numerical decay.
  - **Oblateness (Zonal Harmonics):** Select `J2 Only`, `J2 + J3`, `J2 + J3 + J4`, or `Full J2–J6` (WGS-84 / EGM96) to compute analytical secular rates (`dΩ/dt`, `dω/dt`, Sun-Synchronous & Critical Inclination flags, J3 eccentricity oscillation) and a linked 4-panel RK4 evolution chart (Altitude/SMA, Eccentricity, RAAN, Argument of Perigee).
  - **Drag + Oblateness & Full Force Model:** Adaptive Dormand–Prince **RK4(5)** propagation over the **WGS-84 ellipsoid**, coupling dynamic **NRLMSISE-00** atmospheric drag (`F10.7`, `Ap`, LST), **J2–J6** zonal harmonics, **Solar Radiation Pressure (SRP)** with conical Earth umbra/penumbra shadow, and **Sun/Moon 3rd-body** gravity.
- **Maneuver Planner:**
  - **Hohmann Transfer**, **Bi-Elliptic Transfer**, **Plane Change** (pure & combined), **Phasing Rendezvous**, universal-variable **Lambert Transfer**, and Edelbaum **Low-Thrust Spiral** (electric propulsion).
  - Reports individual burn `Δv`, total `Δv`, transfer duration, Tsiolkovsky propellant mass (`Isp`), and 2D orbit geometry with burn markers.
- **Mission Digital Twin:** End-to-end coupled **Solar (`F10.7`/`Ap`) → NRLMSISE-00 Thermosphere & AO Fluence → Full-Force RK4(5) Orbit → Annual Station-Keeping `Δv` & Propellant Budget** mode inside the Orbit tab.
- **Satellite Class Recommendations:** Choosing a class in **Recommendations & Orbital Details** automatically fills representative `Mass` and `Area` values and outputs regime classification (`VLEO/LEO/MEO/GEO/HEO`), ballistic coefficient, natural lifetime estimate, live J2 secular drift, propulsion class, and debris-shell safety guidance.

---

## 5. Live Satellite Real-Time TLE Tracker

![Live Satellite Tab — Annotated Real-Time 1x TLE Tracker](../paints/manual/fig3_live_satellite.png)
*Figure 3 — Live Satellite Tab annotated walkthrough tracking ISS (ZARYA) in real time with solar terminator, visibility footprint, UTC telemetry, and live Altitude & Speed graphs.*

- Propagates NORAD **Two-Line Elements (TLE)** with **SGP4-enhanced** Brouwer elements, $B^*$ drag, J2/J4 secular rates, short-period J2 corrections, WGS-84 geodetic coordinates, and IAU-1982 GMST Earth rotation at exact `1x` real-time orbital speed.
- Includes built-in presets (`ISS`, `Hubble`, `NOAA-19`, `Sentinel-2A`, `GPS`, `Molniya`, `GEO`), custom 2-line TLE entry, and one-click **Fetch CelesTrak** live TLE refresh.
- Switch seamlessly between **2D Earth Map** (with solar terminator & visibility footprint), **3D Textured Globe** (with **Lock Globe**), and **Pass Skyplot** (24-hour Observer Az/El polar pass chart with AOS/TCA/LOS & UHF Doppler shift).

---

## 6. Astronomical Image Processing

![Image Processing Tab — Annotated Interstellar Extinction & Histogram](../paints/manual/fig4_image_processing.png)
*Figure 4 — Image Processing Tab annotated walkthrough performing Interstellar Extinction photometry across equal-width Region 1 and Region 2 nebula crops with overlaid luminance histograms.*

- **Scientific Formats & Linearization:** Supports pure-NumPy **FITS (`.fits`/`.fit`)** images (asinh ZScale display stretch + exact linear ADU counts) and applies IEC **sRGB-to-Linear** decoding for PNG/JPG photometry.
- **Interstellar Extinction:** Crop a dusty nebula interior (Region 1) and clean background sky (Region 2) to calculate transmission ratio, optical depth (`τ`), extinction (`A_λ`), SNR, multi-band RGB reddening ($A_R, A_G, A_B$, color excess $E(B-V)$), and overlaid luminance histograms.
- **Stellar Parallax:** Fits sub-pixel **2D Gaussian PSF** centroids with annular sky subtraction to report centroid shift, seeing **FWHM** (`px` & `arcsec`), parallax angle, and distance in parsecs and light-years.
- **Supernova Photometry:** Performs **circular aperture + sigma-clipped annular sky** photometry to compute net source flux, formal CCD SNR, FWHM, flux ratio, and magnitude change (`Δm`).

---

## 7. Preferences, PDF Reports & Notifications

- **Edit → Preferences:** Toggle Dark / Light mode, select the global forecasting method (`T.S.E`, `ARIMA`, `SARIMA`, `LSTM`), set monthly/daily solar timeline, and customize Qt style and font size.
- **Embedded PDF Reports (`Paper`):** Generates a PDF using pure PyQt6 `QPdfWriter` and previews it directly inside the graph pane with zoom (`−`, `Fit`, `+`), print, save, and `← Graph` controls.
- **Background Execution & Notifications:** Long computations run in background threads (`QThread`) and display a compact theme-matched completion notification popup when finished.

---

## 8. Crash Explanation, Error Diagnostics & Recovery Guide

> **Quick First Aid:** If calculations appear stale or inconsistent after editing preferences, click **Edit → Clear Cache** or restart via **File → Restart**. Always launch Star-Light from the project root directory so relative paths (`paints/`, `data/`, `ui/`) resolve cleanly.

| Symptom / Error Message | Root Cause | Solution / Recovery Steps |
|---|---|---|
| **Startup Splash:** `Checksum Verification Warning / Modified files` | Tracked files were modified, added, or deleted after `checksums.json` was generated. | Inspect the listed files. If your edits are intentional, run `python3 -m methods.integrity --generate` and verify with `--verify`. |
| `ModuleNotFoundError: No module named 'PyQt6'` (or `pyqtgraph` / `numpy`) | Launched with a Python environment missing the 3 required dependencies. | Run `./install.sh` (Linux/macOS) or `install.bat` (Windows), or `pip install PyQt6 pyqtgraph numpy`. |
| `Could not load the Qt platform plugin "xcb"` or stale DPR warning on Linux | Missing X11/Wayland system libraries or mixed Wayland scaling. | Install `libxcb-cursor0` / `libegl1`, or launch with `QT_QPA_PLATFORM=xcb python3 main.py`. Use `QT_QPA_PLATFORM=offscreen` for headless testing. |
| `Phasing orbit perigee enters atmosphere` / `rb <= max(r1, r2)` / `r <= 6378.1 km` | Invalid orbital geometry (altitude entered instead of geocentric radius, or phasing catch-up too aggressive for 1 revolution). | Enter geocentric radii (`6378 + altitude`). Increase **Periods** (3–6 revs) for low-LEO phasing, and ensure `rb > max(r1, r2)` for Bi-Elliptic transfers. |
| `Invalid TLE` or drifted groundtrack in Live Satellite | Truncated/malformed TLE lines or an outdated TLE epoch. | Paste both full 69-character lines starting with `1 ` and `2 `, click **Track TLE**, then click **Sync UTC Now**. |
| `SARIMA requires 7 integers` or Manual CSV parse failure | Incomplete SARIMA parameters, non-numeric CSV values, wrong column index, or series shorter than `2 × Seasonality`. | Provide 7 comma-separated integers (e.g. `2, 1, 0, 1, 1, 0, 12`). Keep Date in Column 1, select Column ≥ 2, and set Seasonality ≤ half the dataset length. |
| `Unable to fetch live events right now` | Offline network, firewall/proxy blocking `seasky.org`, or remote timeout. | Cached events load automatically from `temp/astro_events_cache.json`. Click **Refresh** when back online. |
| `Please click Plot first` (on Paper) or blank Earth background | Clicking **Paper** before generating a plot, or missing `paints/earth.jpg`. | Click **Plot** first to capture the visualization, and verify `paints/earth.jpg` is present in `paints/`. |

---

*Star-Light v2.0.0 — Islam Reda Ahmed & Rahma Ashraf Khalil (MIT License)*
