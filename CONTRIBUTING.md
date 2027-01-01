# Contributing to Star-Light

Thank you for your interest in contributing to **Star-Light**!

## Development Setup

```bash
git clone https://github.com/Islamtrabeih/Star_Light.git
cd Star_Light
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Guidelines

1. Keep third-party dependencies minimal — prefer **PyQt6**, **PyQtGraph**, **NumPy**, and the Python standard library.
2. Follow PEP 8 formatting and keep UI logic separated from numerical calculations (`atmosphere/`, `solar/`, `orbit/`, `methods/`).
3. Test both **Dark** and **Light** themes when modifying `ui/` or `.qss` stylesheets.
4. After changing any project files, regenerate and verify the SHA-256 integrity manifest before committing:
   ```bash
   python3 -m methods.integrity --generate
   python3 -m methods.integrity --verify
   ```
5. Open a Pull Request describing the motivation, changes, and verification steps.
