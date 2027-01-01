"""Orbital mechanics, groundtrack, debris, lifetime, and visualization modules."""

import importlib

__all__ = ["visual", "debris", "groundtrack", "lifetime", "orbit", "perturbation", "manuver", "tle"]


def __getattr__(name: str):
    if name in __all__:
        return importlib.import_module(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
