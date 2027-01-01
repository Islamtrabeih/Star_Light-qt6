# Changelog

All notable changes to **Star-Light** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [2.0.0] - 2027-01-01

### Added
- **PyQtGraph Native Visualization Engine** (`methods/plot.py`): Replaced Plotly and `QtWebEngineView` across all tabs with embedded PyQtGraph layouts, crosshair coordinate readout, mini overview range sliders (`6M`, `1Y`, `5Y`, `All`), smart transparent toolbar buttons, and PNG export.
- **3D Textured Earth Sphere & 2D Earth Map** (`methods/globe.py`): Renders `paints/earth.jpg` directly onto a 2D equirectangular map and wraps it around an interactive, mouse-rotatable 3D shaded sphere (pure NumPy + PyQtGraph, zero PyOpenGL required) for both the **Orbit** and **Live Satellite** tabs.
- **Orbital Maneuvers** (`orbit/manuver.py`, `ui/orbit_ui.py`): Added **Hohmann Transfer**, **Bi-Elliptic Transfer**, **Plane Change** (pure & combined Hohmann + apogee inclination change), and **Orbital Phasing** maneuvers with Tsiolkovsky propellant estimation (`Δv`, propellant mass fraction) and interactive 2D transfer orbit plots with burn markers.
- **Zonal Harmonics Perturbations & Combined Drag + Oblateness** (`orbit/perturbation.py`, `ui/orbit_ui.py`): Added Earth oblateness zonal harmonics (**J2 Only**, **J2 + J3**, **J2 + J3 + J4**, and **Full J2–J6**) with analytical secular rates (Sun-Synchronous & critical inclination diagnostics) and RK4 numerical propagation, plus simultaneous **Drag + Oblateness** coupling (NRLMSISE-00 atmospheric drag + J2–J6 oblateness) visualized in a linked 4-panel dashboard (Altitude/SMA, Eccentricity, RAAN, Argument of Perigee).
- **Interactive User Manual & PDF Export** (`docs/User_Manual.md`, `ui/manual_viewer.py`, `paints/Manual.pdf`): Added a comprehensive Markdown & PyQt6-generated PDF user manual linked directly from **Help → User Manual** inside the app.
- **GitHub Packaging & Cross-Platform Installers**: Added `requirements.txt`, `pyproject.toml`, `install.sh`, `install.bat`, `LICENSE` (MIT), `.gitignore`, `CONTRIBUTING.md`, and `.github/ISSUE_TEMPLATE/` templates.
- **Live Real-Time TLE Satellite Tracker** (`methods/live_satellite.py`, `orbit/tle.py`): Dedicated **Live Satellite** tab propagating NORAD Two-Line Elements (TLE) at exact 1x real-time orbital speed with J2 secular perturbations, IAU-1982 GMST Earth rotation, solar day/night terminator, ground visibility footprint, and live Altitude / Speed telemetry plots.
- **LSTM Deep-Learning Forecaster** (`methods/lstm.py`): Added `LSTMForecaster` (automatic PyTorch acceleration when available, with a fast built-in vectorized pure-NumPy + Adam BPTT fallback and log-scale support) across Atmosphere, Solar Activity, and Manual CSV forecasting.
- **Embedded Pure-PyQt6 PDF Report Generator & Viewer** (`methods/pdf_tools.py`): Generates PDF reports via `PyQt6.QtGui.QPdfWriter` and previews them directly inside each tab's graph layout with compact transparent controls (`← Graph`, `−`, `⤢ Fit`, `+`, `⎙ Print`, `⤓ PDF`).
- **Activated Theme-Matched Splash Screen & SHA-256 Integrity Checker** (`ui/splash.py`, `methods/integrity.py`, `checksums.json`): Verifies project directories and SHA-256 checksums for all project files on startup with `paints/star_Layer.png` branding.
- **Background Long-Task Notifications** (`methods/notifier.py`): Runs heavy computations off the UI thread (`QThread`) and shows a theme-matched completion toast popup + system tray alert when finished.
- **Startup Monthly Astronomical Events Popup** (`ui/astro_events.py`): Fetches current-month celestial events from SeaSky.org on launch with local offline caching.
- **Upgraded Astronomical Image Processing Tab** (`ui/image_ui.py`): Pure PyQt6 + NumPy + PyQtGraph analysis for **Extinction**, **Parallax**, and **Supernova** photometry with scene-accurate dual equal-width cropping views and intensity histograms.

### Changed
- **Full PyQt5 → PyQt6 Migration**: Removed all remaining `PyQt5` and `QtWebEngineWidgets` references.
- **Minimal Dependency Footprint**: Reduced required third-party packages in `packages.txt` to just **3 packages**: `PyQt6`, `pyqtgraph`, and `numpy` (removed `plotly`, `scipy`, `python-dateutil`, `fpdf`, `pandas`, `Pillow`, `PyOpenGL`).
- **Performance Enhancements**: LRU-cached NRLMSISE-00 multi-property outputs, two-stage coarse + pure-NumPy Nelder-Mead Holt-Winters optimizer, vectorized ARIMA/SARIMA/ACF/PACF/decomposition, NumPy-vectorized groundtrack propagation, and mtime-cached CSV/date loading.
- **Unified Dark & Light UI Design**: Matching pill-rounded buttons, equal-size active/disabled spinboxes, fully rounded vertical pill tabs, sharp square data tables, wider (+1/3) Recommendations panels, settings-controlled forecasting method, and `paints/star.png` application icon.

### Fixed
- Fixed `Orbit.coe_from_sv` RAAN zeroing bug, `GroundTrack` `sin(radians(Eo))` bug, `CalassicalLifetime` height state reset bug, `SolarPrediction.information()` missing `cos`/`pi` & return value, `CMEs_av24.csv` `(blank)` row parsing crash, missing Argon unit mapping, and `ui/orbit_ui.py` `gmi` spinbox bug.

## [0.1.0] - 2025-12-07

### Added
- Initial PyQt5/Plotly desktop application with Atmosphere (NRLMSISE-00), Solar Activity (SSN, F10.7, Irradiance, CME), Orbital Groundtrack/Debris/Lifetime, and Image Processing tabs.
