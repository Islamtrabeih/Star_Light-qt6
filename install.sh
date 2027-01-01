#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

echo "=========================================="
echo "  Star-Light v$(cat VERSION) Installer"
echo "=========================================="

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 (3.10+) is required." >&2
    exit 1
fi

echo "[1/3] Creating virtual environment in .venv..."
python3 -m venv .venv
source .venv/bin/activate

echo "[2/3] Installing minimal dependencies (PyQt6, pyqtgraph, numpy)..."
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo "[3/3] Verifying project SHA-256 checksums..."
python -m methods.integrity --verify

if [[ "$(uname -s)" == "Linux" && -d "${HOME}/.local/share/applications" ]]; then
    DESKTOP_FILE="${HOME}/.local/share/applications/star-light.desktop"
    cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Star-Light
Comment=Astronomical Forecasting, Orbital Mechanics & Live TLE Satellite Tracker
Exec=${APP_DIR}/.venv/bin/python ${APP_DIR}/main.py
Path=${APP_DIR}
Icon=${APP_DIR}/paints/star.png
Terminal=false
Categories=Science;Astronomy;Education;
EOF
    echo "Installed desktop launcher: $DESKTOP_FILE"
fi

echo ""
echo "Installation complete! Launch Star-Light with:"
echo "  source .venv/bin/activate && python main.py"
