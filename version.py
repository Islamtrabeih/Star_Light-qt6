"""Central Star-Light version metadata."""

from pathlib import Path

_VERSION_FILE = Path(__file__).resolve().parent / "VERSION"

__app_name__ = "Star-Light"
__version__ = _VERSION_FILE.read_text(encoding="utf-8").strip() if _VERSION_FILE.exists() else "2.0.0"
__version_info__ = tuple(int(p) for p in __version__.split(".") if p.isdigit())
__release_date__ = "2027-01-01"
