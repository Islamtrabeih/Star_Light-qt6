"""Core calculation, forecasting, integrity, and plotting modules."""

import importlib

__all__ = [
    "loadcash",
    "load",
    "arima",
    "constants",
    "globe",
    "implement",
    "integrity",
    "live_satellite",
    "lstm",
    "mathematics",
    "msise00",
    "notifier",
    "pdf_tools",
    "plot",
    "sarima",
    "smoothing",
]


def __getattr__(name: str):
    if name in __all__:
        return importlib.import_module(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
