"""Load configs/default.yaml. Env overrides: INV_<SECTION>__<KEY>=value (value parsed as YAML)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "default.yaml"


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    cfg: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key, val in os.environ.items():
        if key.startswith("INV_") and "__" in key:
            section, name = key[4:].lower().split("__", 1)
            cfg.setdefault(section, {})[name] = yaml.safe_load(val)
    return cfg
