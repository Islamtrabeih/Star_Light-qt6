# Star-Light v2.0.0 — User Manual

Welcome to **Star-Light**, an astronomical forecasting, orbital mechanics, real-time TLE satellite tracking, and image analysis desktop suite built with **PyQt6**, **PyQtGraph**, and **NumPy**.

---

## 1. Quick Start & Installation

### Requirements
- Python **3.10+**
- Only **3 required packages**: `PyQt6`, `pyqtgraph`, `numpy`

### Install & Run
```bash
# Linux / macOS
./install.sh
source .venv/bin/activate
python3 main.py

# Or manually with pip
pip install -r requirements.txt
python3 main.py
```

On Windows, run `install.bat` and then `.venv\Scripts\python main.py`.

---

## 2. Startup Flow: Splash Screen, SHA-256 Check & Monthly Events

1. **Theme-Matched Splash Screen**: Displays the `Star_Light` banner in your active Dark or Light theme and verifies required directories plus **SHA-256 checksums** (`checksums.json`) for every static file in the project.
   - If any file was modified or removed, a warning dialog lists the differences and lets you **Abort** or **Ignore** and continue.
   - You can also run checksum verification anytime via **Help → Verify Project Checksums**, or from the terminal with `python3 -m methods.integrity --verify`.
2. **Monthly Astronomical Events Popup**: After the main window opens, Star-Light asynchronously fetches the current month's celestial events (meteor showers, moon phases, eclipses, oppositions, conjunctions) from [SeaSky.org](https://www.seasky.org/astronomy/astronomy-calendar-current.html) and caches them locally for offline access. Reopen anytime via **Help → Monthly Astronomical Events**.

---

## 3. Atmosphere Tab

Forecasts Earth's upper atmosphere (`100–1000 km`) using a cached **NRLMSISE-00** model driven by solar/geomagnetic indices (`data/Index_Data.csv`), or forecasts any custom **Manual CSV** time series.

- **Properties**: Density (`g/cm³`), Temperature (`K`), Atomic Oxygen, Oxygen, Atomic Nitrogen, Nitrogen, Helium, Hydrogen, Argon.
- **Inputs**: Date (`Year`, `Month`), Altitude (`100–1000 km`), Latitude & Longitude.
- **Forecasting Method**: Selected in **Edit → Preferences** (`T.S.E`, `ARIMA`, `SARIMA`, `LSTM`) and reflected live in the method badge & parameter bar (`Itr` for T.S.E; `p, d, q` for ARIMA; `p,d,q,P,D,Q,s` for SARIMA; `W, H, Ep` for LSTM).
- **Actions**:
  - **Result**: Computes the forecast in a background thread and populates the data table.
  - **Plot**: Renders an interactive PyQtGraph time-series chart with crosshair readout, zoom range slider (`6M`, `1Y`, `5Y`, `All`), Reset (`↺`), and PNG export (`⤓ PNG`).
  - **Decompose / Correlation** *(Manual CSV mode)*: 4-panel seasonal decomposition and vectorized ACF/PACF stem plots.
  - **Paper**: Generates a PDF report and displays it directly inside the graph panel with `← Graph`, `−`, `⤢ Fit`, `+`, `⎙ Print`, and `⤓ PDF` controls.
  - **Recommendations**: Select a satellite size class (Femto through Large) to compute orbital drag/atomic-oxygen/thermal risk indices and shielding recommendations.

---

## 4. Solar Activity Tab

Forecasts **Sunspot Number (SSN)**, **F10.7 Solar Radio Flux**, **Total Solar Irradiance (1 AU)**, and **Coronal Mass Ejections (CME)** (`Central PA`, `MPA`, `Width`, `20R Speed`, `Linear Speed`).

- Switch between `monthly` and `daily` timelines in **Edit → Preferences**.
- Supports all 4 forecasting methods (`T.S.E`, `ARIMA`, `SARIMA`, `LSTM`), interactive PyQtGraph charts, satellite summaries, and embedded **Paper** PDF reports.

---

## 5. Orbit Tab

Provides five complete astrodynamics workflows:

### 5.1 Debris Proximity
- Screens `data/Debris.csv` for tracked objects within ±5 km of your satellite's semi-major axis.
- Plot in **2D** (equirectangular Earth map `paints/earth.jpg`) or **3D** (textured Earth sphere — drag to rotate, scroll to zoom).

### 5.2 Groundtrack (2D & 3D)
- Supports **Classic Orbital Elements** (`a`, `e`, `i`, `Ω`, `ω`, `ν`) or **State Vectors (`R`, `V`)** with J2 secular precession.
- Switch between `2D Classic`, `3D Classic`, `2D RV`, and `3D RV`.

### 5.3 Propagate
- Real-time animated playback of the computed groundtrack or 3D textured globe at `1x (Real)` orbital speed (with optional `10x`, `60x`, `300x` playback multipliers and Pause/Play `⏸`/`▶`).

### 5.4 Lifetime / Perturbations
- **Drag**:
  - *Simplified std*: Standard barometric exponential atmosphere decay to 100 km.
  - *Simplified SA*: Solar Flux (`F10.7`) & Geomagnetic Index (`Ap`) lifetime model.
  - *Detailed*: Full numerical RK4 atmospheric drag trajectory & apogee/perigee decay.
- **Oblateness (Zonal Harmonics)**:
  - Choose harmonic order: **J2 Only**, **J2 + J3**, **J2 + J3 + J4**, or **Full J2–J6**.
  - Computes analytical secular drift rates ($\dot{\Omega}$, $\dot{\omega}$, $\dot{M}_0$), Sun-Synchronous and Critical Inclination checks, $J_3$ eccentricity oscillation, and 4-panel RK4 orbital evolution plots.
- **Drag + Oblateness**:
  - Simultaneously integrates **Atmospheric Drag + Earth Zonal Harmonics ($J_2$–$J_6$)** via RK4 to show coupled orbital decay alongside nodal regression and apsidal precession.

### 5.5 Maneuver
- **Hohmann Transfer**: Optimal 2-burn coplanar transfer between $r_1$ and $r_2$ with $\Delta v_1, \Delta v_2$, transfer duration, and Tsiolkovsky propellant estimate.
- **Bi-Elliptic Transfer**: 3-burn transfer via intermediate apoapsis $r_b$ with automatic Hohmann $\Delta v$ comparison.
- **Plane Change**: Pure inclination change ($r_1 = r_2$) or minimum-$\Delta v$ combined Hohmann + apogee plane change ($r_1 \ne r_2$).
- **Phasing Rendezvous**: Multi-revolution phasing orbit to close phase angle $\Delta\theta$.

---

## 6. Live Satellite Tab (Real-Time TLE Tracker)

- Tracks satellites live at **1x real-time orbital speed** synchronized to UTC using NORAD **Two-Line Elements (TLE)**, J2 secular precession, and IAU-1982 GMST Earth rotation.
- Select from built-in TLE presets (**ISS**, **Hubble**, **NOAA-19**, **Sentinel-2A**, **GPS**, **Molniya**, **GEO**) or paste any custom **TLE Line 1 / Line 2** and click **Track TLE**.
- Toggle between **2D Earth Map** (with solar day/night terminator and ground visibility footprint) and **3D Textured Globe** (drag to rotate, scroll to zoom, or enable **Lock Globe** to follow the satellite).
- Live scrolling PyQtGraph telemetry plots display instantaneous Altitude (km) and Orbital Speed (km/s).

---

## 7. Image Processing Tab

Equal-width dual interactive zoom/pan/crop image viewers (`Region 1` and `Region 2`) supporting:
- **Extinction**: Drag to crop inside vs outside a nebula to compute flux ratio, optical depth $\tau$, extinction $A_\lambda$ (mag), and SNR.
- **Parallax**: Computes brightness-weighted star centroids across two epochs, pixel shift, parallax angle (arcsec), and distance in parsecs / light-years.
- **Supernova**: Differential photometry ($\Delta m$) and transient peak location between pre-event and event frames.
- **Plot**: Displays comparative PyQtGraph luminance histograms.

---

## 8. Preferences, Themes & Notifications

- Open **Edit → Preferences** to switch between **Dark Mode** and **Light Mode**, widget style, font family/size, forecasting method (`T.S.E`, `ARIMA`, `SARIMA`, `LSTM`), and Solar timeline (`monthly` / `daily`). Changes apply immediately without restarting.
- Heavy background tasks automatically display a completion toast popup and desktop notification when finished.
- Export active data tables via **File → Save as ... → CSV / TXT** and export any active chart via **File → Export → Graph (PNG)**.
