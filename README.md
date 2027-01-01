<p align="center">
  <img src="paints/star_Layer.png" alt="Star-Light" width="380" />
</p>

<h1 align="center">Star-Light</h1>

<p align="center">
  <strong>Astronomical Forecasting, Orbital Mechanics, Real-Time TLE Satellite Tracking & Image Analysis Suite</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-2.0.0-FBB03B?style=flat-square" alt="Version 2.0.0" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/GUI-PyQt6-41CD52?style=flat-square&logo=qt&logoColor=white" alt="PyQt6" />
  <img src="https://img.shields.io/badge/Plots-PyQtGraph-ED6EA0?style=flat-square" alt="PyQtGraph" />
  <img src="https://img.shields.io/badge/Dependencies-3%20Packages-0F766E?style=flat-square" alt="3 Dependencies" />
</p>

---

## Overview

**Star-Light** is a lightweight, high-speed Python desktop application built with **PyQt6**, **PyQtGraph**, and **NumPy** for space environment forecasting, orbital analysis, real-time satellite tracking, and astronomical image processing.

Designed to run offline with a minimal **3-package dependency footprint**, Star-Light renders all 2D charts, textured 3D Earth globes, live satellite telemetry, and PDF report previews natively inside the main application window.

---

## Key Features

### 1. Earth Atmosphere Forecasting (`Atmosphere` Tab)
- Powered by an LRU-cached **NRLMSISE-00** atmospheric composition model (`100–1000 km`, custom latitude/longitude).
- Forecasts **Density**, **Temperature**, **Atomic Oxygen**, **Oxygen**, **Atomic Nitrogen**, **Nitrogen**, **Helium**, **Hydrogen**, and **Argon** — plus **Manual CSV** time-series upload with seasonal decomposition and ACF/PACF correlation analysis.
- Satellite class risk assessment & material/drag recommendations panel.

### 2. Solar Activity Forecasting (`Solar Activity` Tab)
- Historical & future forecasting for **Sunspot Number (SSN)**, **F10.7 Solar Radio Flux**, **Total Solar Irradiance (1 AU)**, and **Coronal Mass Ejections (CME)** on monthly or daily timelines.

### 3. Forecasting Methods (Configured in `Edit → Preferences`)
| Method | Description |
| :--- | :--- |
| **T.S.E** | Fast Holt-Winters Triple Exponential Smoothing with coarse-to-fine pure-NumPy Nelder-Mead optimization |
| **ARIMA** | Vectorized AutoRegressive Integrated Moving Average (`p, d, q`) |
| **SARIMA** | Vectorized Seasonal ARIMA (`p, d, q, P, D, Q, s`) with $O(\text{steps})$ rolling forecast buffers |
| **LSTM** | Deep-learning Long Short-Term Memory forecaster (auto-accelerated with PyTorch if installed; fast built-in pure-NumPy + Adam BPTT engine otherwise) |

### 4. Orbital Mechanics, Perturbations, Maneuvers & 2D/3D Textured Earth Globe (`Orbit` Tab)
- **Groundtrack (2D & 3D)**: Classic orbital elements or `R, V` state vectors with J2 nodal/apsidal precession, rendered over a real equirectangular Earth texture (`paints/earth.jpg`) in 2D or wrapped onto a **rotatable 3D shaded sphere** (drag to rotate, scroll to zoom — no OpenGL required).
- **Debris Proximity**: Fast catalog screening (±5 km semi-major axis) plotted in 2D or 3D.
- **Lifetime & Perturbations**:
  - **Drag**: Standard exponential atmosphere, Solar Activity (`F10.7` / `Ap`), and detailed RK4 atmospheric drag decay.
  - **Oblateness (Zonal Harmonics)**: Supports **J2 Only**, **J2 + J3**, **J2 + J3 + J4**, and **Full J2–J6** analytical secular rates ($\dot{\Omega}, \dot{\omega}, \dot{M}_0$, Sun-Synchronous & Critical Inclination checks) plus 4-panel RK4 orbital evolution plots.
  - **Drag + Oblateness**: Simultaneous RK4 integration of atmospheric drag and zonal harmonics ($J_2$–$J_6$) to model coupled orbital decay and plane drift.
- **Maneuver**: **Hohmann Transfer**, **Bi-Elliptic Transfer**, **Plane Change** (pure or combined apogee burn), and **Phasing Rendezvous** with $\Delta v$ breakdown, transfer duration, Tsiolkovsky propellant estimate, and interactive 2D transfer diagrams.
- **Propagate**: Animated real-time orbital propagation player.

### 5. Real-Time TLE Live Satellite Tracker (`Live Satellite` Tab)
- Tracks satellites at exact **1x real-time orbital speed** synchronized to UTC using NORAD **Two-Line Elements (TLE)**, J2 secular precession, and IAU-1982 GMST Earth rotation.
- Includes presets (**ISS**, **Hubble**, **NOAA-19**, **Sentinel-2A**, **GPS**, **Molniya**, **GEO**) and editable TLE Line 1 / Line 2 inputs.
- Displays 2D Earth map or 3D textured globe, solar day/night terminator, ground visibility footprint, and live scrolling Altitude & Orbital Velocity telemetry charts.

### 6. Astronomical Image Processing (`Image Processing` Tab)
- Equal-width dual interactive zoom/pan/crop image views (pure PyQt6 `QImage` + NumPy).
- Supports **Interstellar Extinction** ($\tau$, $A_\lambda$, SNR), **Stellar Parallax** (brightness-weighted centroid shift & parsec/light-year distance), and **Supernova Photometry** ($\Delta m$) with embedded PyQtGraph luminance histograms.

### 7. Native PyQt6 PDF Reports, Integrity Verification & Startup Events
- **Embedded PDF Viewer**: Clicking **Paper** generates a report via `PyQt6.QtGui.QPdfWriter` and displays it directly inside the graph panel with compact transparent toolbar controls (`← Graph`, `−`, `⤢ Fit`, `+`, `⎙ Print`, `⤓ PDF`).
- **Theme-Matched Splash Screen & SHA-256 Checker**: Verifies project directories and SHA-256 checksums ([checksums.json](checksums.json)) for all included files on startup.
- **Long-Task Notifications**: Heavy computations run asynchronously in `QThread` workers and show a completion toast + system notification when finished.
- **Startup Astronomical Events**: Automatically fetches this month's celestial events from [SeaSky.org](https://www.seasky.org/astronomy/astronomy-calendar-current.html) with offline caching.
- **Unified Dark & Light Themes**: Pill-rounded buttons, spinboxes, and vertical tabs with matching geometry in both dark and light modes.

---

## Installation

Star-Light requires **Python 3.10+** and only **3 third-party packages**:

### Quick Install (Recommended)

**Linux / macOS:**
```bash
git clone https://github.com/Islamtrabeih/Star_Light.git
cd Star_Light
./install.sh
source .venv/bin/activate
python3 main.py
```

**Windows:**
```bat
git clone https://github.com/Islamtrabeih/Star_Light.git
cd Star_Light
install.bat
.venv\Scripts\python main.py
```

**Manual pip install:**
```bash
pip install -r requirements.txt
# or editable package install:
pip install -e .
```

`requirements.txt`:
```text
PyQt6>=6.4.0
pyqtgraph>=0.13.0
numpy>=1.24.0
```

*(Optional: `pip install -e ".[torch]"` enables PyTorch acceleration for LSTM forecasting; without it, the built-in vectorized NumPy LSTM runs automatically.)*

See [docs/User_Manual.md](docs/User_Manual.md) (or **Help → User Manual** inside the app) for the complete guide.

---

## Usage

Launch the application (splash screen + SHA-256 check → main window + monthly events popup):

```bash
python3 main.py
```

### SHA-256 File Integrity CLI

```bash
# Verify all project files against checksums.json
python3 -m methods.integrity --verify

# Regenerate checksums.json after modifying project files
python3 -m methods.integrity --generate
```

---

## Project Structure

```text
Star_Light/
├── main.py                  # Entrypoint (Splash Screen -> MainWindow -> Events Popup)
├── version.py               # Central version module reading VERSION
├── VERSION                  # Semantic version (2.0.0)
├── CHANGELOG.md             # Release history
├── CONTRIBUTING.md          # Contribution guide
├── LICENSE                  # MIT License
├── pyproject.toml           # PEP 621 package metadata
├── requirements.txt         # Minimal 3-package pip dependencies
├── packages.txt             # Dependency list mirror
├── install.sh / install.bat # Automated Linux/macOS & Windows installers
├── checksums.json           # SHA-256 manifest for all project files
├── docs/User_Manual.md      # Markdown user manual
├── atmosphere/              # NRLMSISE-00 composition, prediction, plotting, recommendations, PDF
├── solar/                   # Solar activity prediction, plotting, PDF
├── orbit/                   # Orbital mechanics, TLE, groundtrack, debris, lifetime, maneuvers, perturbations
├── methods/                 # T.S.E, ARIMA, SARIMA, LSTM, PyQtGraph plots, 3D globe, PDF viewer, integrity
├── ui/                      # PyQt6 main window, tabs, splash, preferences, manual, events dialog, QSS
├── data/                    # Solar, geomagnetic, CME, and orbital debris datasets
└── paints/                  # App icons (star.png, star_Layer.png), Earth texture (earth.jpg), Manual.pdf
```

---

## Authors & Contact

- **Islam Reda Ahmed** — Astronomy Scientist, Al-Azhar University, Egypt (`Islamtrabeih@azhar.edu.eg`)
- **Rahma Ashraf Khalil** — Physicist, Ain-Shams University, Egypt (`Rahmaashraf64@gmail.com`)

See [CHANGELOG.md](CHANGELOG.md) for version history and [UNUSED_FILES.md](UNUSED_FILES.md) for the legacy file audit.
