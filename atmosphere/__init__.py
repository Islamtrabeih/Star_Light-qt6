"""Atmosphere forecasting, composition, plotting, and recommendation modules."""

import importlib

__all__ = ["legacy_predict", "plotter", "predict", "composition", "pdf_geni", "recommendation"]


def __getattr__(name: str):
    if name in __all__:
        return importlib.import_module(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
