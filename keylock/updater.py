"""Comprobación e instalación de actualizaciones desde GitHub Releases."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

from . import __version__

GITHUB_REPO = "cpm2608/keylock-tray"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"


def parse_version(version_str: str) -> tuple[int, ...]:
    """Convierte etiquetas tipo 'v1.2.3' o '1.2.3' en tupla numérica comparable."""
    cleaned = version_str.strip().lstrip("vV")
    nums = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str = __version__) -> bool:
    return parse_version(latest) > parse_version(current)


def detect_package_format() -> str:
    """Detecta si el sistema usa paquetes .deb (Ubuntu/Debian) o .rpm (Fedora)."""
    if os.path.exists("/etc/fedora-release") or os.path.exists("/etc/redhat-release"):
        return "rpm"
    if os.path.exists("/etc/debian_version"):
        return "deb"
    if shutil.which("dnf") or shutil.which("rpm"):
        return "rpm"
    if shutil.which("apt") or shutil.which("dpkg"):
        return "deb"
    return "unknown"


def find_matching_asset(assets: list[dict], pkg_fmt: str) -> dict | None:
    """Busca el archivo .deb o .rpm correspondiente dentro de los assets del release."""
    if pkg_fmt not in ("deb", "rpm"):
        return None
    suffix = f".{pkg_fmt}"
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if name.endswith(suffix) and asset.get("browser_download_url"):
            return asset
    return None


def check_for_updates(current_version: str = __version__, timeout: int = 10) -> dict:
    """Consulta el último release en GitHub y lo compara con la versión actual."""
    req = urllib.request.Request(
        LATEST_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"keylock-tray/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "current_version": current_version,
            "has_update": False,
            "error": f"GitHub respondió con HTTP {exc.code}.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "current_version": current_version,
            "has_update": False,
            "error": f"No se pudo conectar con GitHub: {exc}",
        }

    tag = str(data.get("tag_name", "")).strip()
    latest = tag.lstrip("vV")
    assets = data.get("assets") or []
    pkg_fmt = detect_package_format()
    matching = find_matching_asset(assets, pkg_fmt)

    return {
        "ok": True,
        "current_version": current_version,
        "latest_version": latest,
        "tag_name": tag,
        "has_update": is_newer_version(latest, current_version),
        "release_url": str(data.get("html_url") or RELEASES_PAGE_URL),
        "notes": str(data.get("body") or ""),
        "package_format": pkg_fmt,
        "asset": matching,
    }


def download_and_install_update(asset: dict, pkg_fmt: str) -> dict:
    """Descarga el paquete .deb/.rpm e inicia la instalación con pkexec."""
    url = str(asset.get("browser_download_url", ""))
    name = os.path.basename(str(asset.get("name", f"keylock-update.{pkg_fmt}")))
    if not url:
        return {"ok": False, "error": "URL de descarga inválida."}

    if not shutil.which("pkexec"):
        return {
            "ok": False,
            "error": "No se encontró pkexec. Descarga el paquete manualmente desde GitHub.",
        }

    tmp_dir = tempfile.mkdtemp(prefix="keylock-update-")
    dest_path = os.path.join(tmp_dir, name)
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": f"keylock-tray/{__version__}"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest_path, "wb") as out:
            shutil.copyfileobj(resp, out)

        if pkg_fmt == "deb":
            cmd = ["pkexec", "apt", "install", "-y", dest_path]
        elif pkg_fmt == "rpm":
            cmd = ["pkexec", "dnf", "install", "-y", dest_path]
        else:
            return {"ok": False, "error": f"Formato de paquete no soportado: {pkg_fmt}"}

        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return {"ok": True, "installed": name}

        detail = (proc.stderr or proc.stdout or "").strip()
        if proc.returncode in (126, 127):
            return {"ok": False, "error": "Instalación cancelada o sin autorización."}
        return {
            "ok": False,
            "error": detail or f"El instalador terminó con código {proc.returncode}.",
        }
    except Exception as exc:
        return {"ok": False, "error": f"Error descargando o instalando: {exc}"}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
