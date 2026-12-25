"""Detección de teclados vía /proc/bus/input/devices y bloqueo exclusivo con EVIOCGRAB.

No requiere dependencias externas: usa únicamente la librería estándar de Python
y la interfaz ioctl del kernel Linux (<linux/input.h>).
"""

from __future__ import annotations

import errno
import fcntl
import os
import re
import select
import threading
import time
from dataclasses import dataclass

# Linux <linux/input.h>: #define EVIOCGRAB _IOW('E', 0x90, int)
EVIOCGRAB = 0x40044590

# Bits de tipo de evento en EV
EV_KEY = 0x01
EV_REL = 0x02
EV_ABS = 0x03
EV_REP = 0x14  # 20

# Códigos de tecla estándar de teclado (linux/input-event-codes.h)
KEY_ESC = 1
KEY_Q = 16
KEY_P = 25
KEY_ENTER = 28
KEY_A = 30
KEY_L = 38
KEY_Z = 44
KEY_M = 50
KEY_SPACE = 57
# Rango de letras QWERTY para distinguir un teclado real de botones/ratones
_LETTER_KEYS = tuple(range(KEY_Q, KEY_P + 1)) + tuple(range(KEY_A, KEY_L + 1)) + tuple(range(KEY_Z, KEY_M + 1))
_MIN_LETTER_KEYS = 20

PROC_INPUT_DEVICES = "/proc/bus/input/devices"


@dataclass(frozen=True)
class InputDevice:
    name: str
    event_path: str
    phys: str = ""
    uniq: str = ""
    bus: str = ""


def _parse_hex_bitmask(mask_str: str) -> int:
    """Convierte una cadena de bitmask de /proc/bus/input/devices a entero.

    El kernel imprime bloques hexadecimales de 32 o 64 bits separados por espacios,
    con la palabra más significativa primero.
    """
    parts = mask_str.strip().split()
    if not parts:
        return 0
    # Detectar ancho de palabra (normalmente 16 chars hex en 64-bit, 8 en 32-bit)
    word_bits = 64 if max(len(p) for p in parts) > 8 else 32
    value = 0
    for part in parts:
        value = (value << word_bits) | int(part, 16)
    return value


def _has_bit(mask: int, bit: int) -> bool:
    return bool((mask >> bit) & 1)


def is_keyboard_capabilities(ev_mask: int, key_mask: int) -> bool:
    """Determina si un dispositivo es un teclado real por sus capacidades EV/KEY.

    Excluye ratones, touchpads, botones de encendido y mandos para que el usuario
    siempre pueda seguir moviendo el ratón y haciendo clic en el icono de bandeja.
    """
    if not _has_bit(ev_mask, EV_KEY):
        return False

    # Contar cuántas teclas de letras estándar soporta
    letter_count = sum(1 for k in _LETTER_KEYS if _has_bit(key_mask, k))
    if letter_count < _MIN_LETTER_KEYS:
        return False

    # Un teclado real tiene Enter y Espacio
    if not (_has_bit(key_mask, KEY_ENTER) and _has_bit(key_mask, KEY_SPACE)):
        return False

    # Si tiene ejes relativos/absolutos de puntero, evitar bloquear touchpads/ratones
    # puros (algunos receptores inalámbricos exponen un event separado para ratón y otro para teclado).
    if _has_bit(ev_mask, EV_ABS):
        return False

    return True


def parse_input_devices(content: str) -> list[InputDevice]:
    """Parsea el contenido de /proc/bus/input/devices y devuelve los teclados detectados."""
    devices: list[InputDevice] = []
    blocks = re.split(r"\n\s*\n", content.strip())

    for block in blocks:
        name = ""
        phys = ""
        uniq = ""
        bus = ""
        handlers: list[str] = []
        ev_mask = 0
        key_mask = 0

        for raw_line in block.splitlines():
            line = raw_line.strip()
            if line.startswith("I:"):
                m = re.search(r"Bus=([0-9a-fA-F]+)", line)
                if m:
                    bus = m.group(1)
            elif line.startswith("N: Name="):
                name = line[len("N: Name=") :].strip().strip('"')
            elif line.startswith("P: Phys="):
                phys = line[len("P: Phys=") :].strip()
            elif line.startswith("U: Uniq="):
                uniq = line[len("U: Uniq=") :].strip()
            elif line.startswith("H: Handlers="):
                handlers = line[len("H: Handlers=") :].strip().split()
            elif line.startswith("B: EV="):
                ev_mask = _parse_hex_bitmask(line[len("B: EV=") :])
            elif line.startswith("B: KEY="):
                key_mask = _parse_hex_bitmask(line[len("B: KEY=") :])

        if not is_keyboard_capabilities(ev_mask, key_mask):
            continue

        for h in handlers:
            if re.fullmatch(r"event\d+", h):
                devices.append(
                    InputDevice(
                        name=name or h,
                        event_path=f"/dev/input/{h}",
                        phys=phys,
                        uniq=uniq,
                        bus=bus,
                    )
                )
                break

    return devices


def detect_keyboards(proc_path: str = PROC_INPUT_DEVICES) -> list[InputDevice]:
    """Lee /proc/bus/input/devices y devuelve la lista de teclados reales."""
    with open(proc_path, "r", encoding="utf-8", errors="replace") as fh:
        content = fh.read()
    return parse_input_devices(content)


class KeyboardLocker:
    """Gestiona el bloqueo exclusivo (EVIOCGRAB) de todos los teclados del sistema.

    - Drena los eventos en un hilo en segundo plano mientras está bloqueado para
      evitar que el buffer del kernel se llene.
    - Re-escanea periódicamente para capturar teclados USB/Bluetooth conectados en caliente.
    - Cuando se desbloquea o se cierra el proceso, el kernel libera EVIOCGRAB automáticamente.
    """

    def __init__(self, rescan_interval: float = 2.0) -> None:
        self._lock = threading.Lock()
        self._locked = False
        self._fds: dict[str, int] = {}
        self._names: dict[str, str] = {}
        self._errors: list[str] = []
        self._rescan_interval = rescan_interval
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._unlock_at: float | None = None

    @property
    def is_locked(self) -> bool:
        with self._lock:
            return self._locked

    @property
    def unlock_remaining(self) -> int:
        with self._lock:
            if not self._locked or self._unlock_at is None:
                return 0
            return max(0, int(round(self._unlock_at - time.monotonic())))

    def status(self) -> dict:
        with self._lock:
            return {
                "locked": self._locked,
                "devices": [
                    {"path": path, "name": self._names.get(path, path)}
                    for path in sorted(self._fds.keys())
                ],
                "errors": list(self._errors),
                "unlock_remaining": (
                    max(0, int(round(self._unlock_at - time.monotonic())))
                    if (self._locked and self._unlock_at is not None)
                    else 0
                ),
            }

    def _grab_missing_devices(self) -> tuple[int, list[str]]:
        """Intenta capturar cualquier teclado que aún no esté bloqueado."""
        grabbed = 0
        errors: list[str] = []
        try:
            keyboards = detect_keyboards()
        except OSError as exc:
            return 0, [f"No se pudo leer {PROC_INPUT_DEVICES}: {exc}"]

        for dev in keyboards:
            if dev.event_path in self._fds:
                continue
            try:
                fd = os.open(dev.event_path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EPERM):
                    errors.append(f"Permiso denegado en {dev.event_path} ({dev.name})")
                elif exc.errno != errno.ENOENT:
                    errors.append(f"Error abriendo {dev.event_path}: {exc}")
                continue

            try:
                fcntl.ioctl(fd, EVIOCGRAB, 1)
            except OSError as exc:
                os.close(fd)
                if exc.errno != errno.ENODEV:
                    errors.append(f"No se pudo bloquear {dev.event_path} ({dev.name}): {exc}")
                continue

            self._fds[dev.event_path] = fd
            self._names[dev.event_path] = dev.name
            grabbed += 1

        return grabbed, errors

    def _release_all(self) -> None:
        for path, fd in list(self._fds.items()):
            try:
                fcntl.ioctl(fd, EVIOCGRAB, 0)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass
            self._fds.pop(path, None)
            self._names.pop(path, None)

    def lock(self, timeout_seconds: int = 0) -> dict:
        with self._lock:
            self._unlock_at = (
                time.monotonic() + timeout_seconds if timeout_seconds and timeout_seconds > 0 else None
            )
            if self._locked:
                _, errs = self._grab_missing_devices()
                self._errors = errs
                return {
                    "locked": True,
                    "devices": [
                        {"path": p, "name": self._names.get(p, p)}
                        for p in sorted(self._fds.keys())
                    ],
                    "errors": list(self._errors),
                    "unlock_remaining": (
                        max(0, int(round(self._unlock_at - time.monotonic())))
                        if self._unlock_at is not None
                        else 0
                    ),
                }

            self._errors = []
            grabbed, errors = self._grab_missing_devices()
            self._errors = errors

            if grabbed == 0:
                self._release_all()
                self._locked = False
                self._unlock_at = None
                return {
                    "locked": False,
                    "devices": [],
                    "errors": errors or ["No se encontraron teclados para bloquear."],
                    "unlock_remaining": 0,
                }

            self._locked = True
            self._stop_event.clear()
            self._worker = threading.Thread(target=self._drain_loop, daemon=True, name="keylock-drain")
            self._worker.start()

            return {
                "locked": True,
                "devices": [
                    {"path": p, "name": self._names.get(p, p)}
                    for p in sorted(self._fds.keys())
                ],
                "errors": list(self._errors),
                "unlock_remaining": (
                    max(0, int(round(self._unlock_at - time.monotonic())))
                    if self._unlock_at is not None
                    else 0
                ),
            }

    def unlock(self) -> dict:
        with self._lock:
            self._stop_event.set()
            self._locked = False
            self._unlock_at = None
            self._release_all()
            self._errors = []
            return {
                "locked": False,
                "devices": [],
                "errors": [],
                "unlock_remaining": 0,
            }

    def toggle(self, timeout_seconds: int = 0) -> dict:
        if self.is_locked:
            return self.unlock()
        return self.lock(timeout_seconds=timeout_seconds)

    def _drain_loop(self) -> None:
        last_scan = time.monotonic()
        while not self._stop_event.is_set():
            with self._lock:
                if not self._locked:
                    break
                if self._unlock_at is not None and time.monotonic() >= self._unlock_at:
                    self._locked = False
                    self._unlock_at = None
                    self._release_all()
                    self._errors = []
                    break
                fds = list(self._fds.items())

            if fds:
                fd_nums = [fd for _, fd in fds]
                try:
                    readable, _, _ = select.select(fd_nums, [], [], 0.25)
                except (OSError, ValueError):
                    readable = []

                dead_paths: list[str] = []
                for path, fd in fds:
                    if fd in readable:
                        try:
                            while os.read(fd, 4096):
                                pass
                        except BlockingIOError:
                            pass
                        except OSError as exc:
                            if exc.errno in (errno.ENODEV, errno.EBADF, errno.EIO):
                                dead_paths.append(path)

                if dead_paths:
                    with self._lock:
                        for path in dead_paths:
                            fd = self._fds.pop(path, None)
                            self._names.pop(path, None)
                            if fd is not None:
                                try:
                                    os.close(fd)
                                except OSError:
                                    pass
            else:
                time.sleep(0.25)

            now = time.monotonic()
            if now - last_scan >= self._rescan_interval:
                last_scan = now
                with self._lock:
                    if self._locked:
                        self._grab_missing_devices()
