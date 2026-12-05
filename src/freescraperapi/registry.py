"""Discover every Provider subclass under freescraperapi.providers."""

from __future__ import annotations

import importlib
import inspect
import pkgutil

from freescraperapi import providers as _pkg
from freescraperapi.providers.base import Provider


def load() -> dict[str, Provider]:
    found: dict[str, Provider] = {}
    for mod in pkgutil.iter_modules(_pkg.__path__):
        if mod.name == "base":
            continue
        module = importlib.import_module(f"{_pkg.__name__}.{mod.name}")
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, Provider) and "spec" in vars(cls) and cls.__module__ == module.__name__:
                inst = cls()
                if inst.spec.id in found:
                    raise RuntimeError(f"duplicate provider id {inst.spec.id}")
                found[inst.spec.id] = inst
    return dict(sorted(found.items()))
