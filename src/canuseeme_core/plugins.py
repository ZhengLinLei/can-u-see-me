"""Loads components by short built-in name ("piper") or by import path ("my_pkg.tts:MyTTS").

This is how users extend the robot without touching the core: write a class
with the same constructor as the built-in one and put its import path in the config.
"""

import importlib
from typing import Any


def load_object(spec: str) -> Any:
    module_name, _, attribute = spec.partition(":")
    if not attribute:
        raise ValueError(f"expected 'package.module:Name', got {spec!r}")
    return getattr(importlib.import_module(module_name), attribute)


def resolve(name_or_spec: str, builtins: dict[str, str]) -> Any:
    spec = builtins.get(name_or_spec, name_or_spec)
    if ":" not in spec:
        raise ValueError(f"unknown component {name_or_spec!r}; built-ins are {sorted(builtins)}")
    return load_object(spec)
