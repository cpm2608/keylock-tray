"""Gestión de configuración persistente de usuario para KeyLock."""

from __future__ import annotations

import json
import os
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "auto_update": False,
    "check_interval_hours": 24,
    "last_check": 0.0,
    "last_notified_version": "",
}


def get_config_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "keylock", "config.json")


def load_config(path: str | None = None) -> dict[str, Any]:
    cfg_path = path or get_config_path()
    data = dict(DEFAULT_CONFIG)
    if not os.path.exists(cfg_path):
        return data
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict):
            for key in DEFAULT_CONFIG:
                if key in raw:
                    data[key] = raw[key]
    except (OSError, ValueError):
        pass
    return data


def save_config(config: dict[str, Any], path: str | None = None) -> bool:
    cfg_path = path or get_config_path()
    try:
        os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
        merged = dict(DEFAULT_CONFIG)
        for key in DEFAULT_CONFIG:
            if key in config:
                merged[key] = config[key]
        tmp_path = cfg_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(merged, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_path, cfg_path)
        return True
    except OSError:
        return False
