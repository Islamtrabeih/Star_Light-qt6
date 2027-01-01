"""Solar activity forecasting, plotting, and report modules."""

import importlib

__all__ = ["plotter", "predict", "pdf_geni"]


def __getattr__(name: str):
    if name in __all__:
        return importlib.import_module(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
