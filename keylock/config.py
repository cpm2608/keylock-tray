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


AUTOSTART_DESKTOP_NAME = "keylock-autostart.desktop"


def get_autostart_path(config_dir: str | None = None) -> str:
    base = config_dir or os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", AUTOSTART_DESKTOP_NAME)


def is_autostart_enabled(path: str | None = None) -> bool:
    """Devuelve True si KeyLock está habilitado para iniciar con la sesión.

    Por defecto el paquete instala /etc/xdg/autostart/keylock-autostart.desktop.
    El usuario puede desactivarlo/reactivarlo con un override en ~/.config/autostart/.
    """
    autostart_path = path or get_autostart_path()
    if not os.path.exists(autostart_path):
        return True
    try:
        with open(autostart_path, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if line.lower() == "hidden=true":
                    return False
                if line.lower() == "x-gnome-autostart-enabled=false":
                    return False
        return True
    except OSError:
        return True


def set_autostart_enabled(enabled: bool, path: str | None = None) -> bool:
    """Activa o desactiva el inicio automático de KeyLock al arrancar la sesión."""
    autostart_path = path or get_autostart_path()
    hidden = "false" if enabled else "true"
    gnome_enabled = "true" if enabled else "false"
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=KeyLock\n"
        "Comment=Icono de bandeja para bloquear/desbloquear el teclado con un clic\n"
        "Exec=/usr/bin/keylock\n"
        "Icon=keylock\n"
        "Terminal=false\n"
        f"Hidden={hidden}\n"
        f"X-GNOME-Autostart-enabled={gnome_enabled}\n"
        "X-KDE-autostart-phase=2\n"
        "OnlyShowIn=GNOME;KDE;XFCE;Cinnamon;MATE;LXQt;\n"
    )
    try:
        os.makedirs(os.path.dirname(autostart_path), exist_ok=True)
        tmp_path = autostart_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_path, autostart_path)
        return True
    except OSError:
        return False
