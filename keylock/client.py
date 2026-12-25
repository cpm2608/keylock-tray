"""Cliente IPC para comunicarse con el servicio keylockd.

Si el servicio no está activo, cae en modo directo (útil para desarrollo o
cuando el usuario pertenece al grupo 'input').
"""

from __future__ import annotations

import json
import socket

from . import SOCKET_PATH
from .devices import KeyboardLocker, detect_keyboards


class KeyLockClient:
    def __init__(self, socket_path: str = SOCKET_PATH) -> None:
        self.socket_path = socket_path
        self._direct_locker: KeyboardLocker | None = None

    def _send(self, payload: dict, timeout: float = 3.0) -> dict | None:
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            with sock:
                sock.connect(self.socket_path)
                sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
                chunks: list[bytes] = []
                while True:
                    data = sock.recv(4096)
                    if not data:
                        break
                    chunks.append(data)
                    if b"\n" in data:
                        break
                raw = b"".join(chunks).decode("utf-8").strip()
                if not raw:
                    return None
                return json.loads(raw)
        except OSError:
            return None
        except json.JSONDecodeError:
            return None

    def daemon_available(self) -> bool:
        resp = self._send({"cmd": "ping"}, timeout=1.0)
        return bool(resp and resp.get("ok"))

    def _get_direct_locker(self) -> KeyboardLocker:
        if self._direct_locker is None:
            self._direct_locker = KeyboardLocker()
        return self._direct_locker

    def status(self) -> dict:
        resp = self._send({"cmd": "status"})
        if resp is not None:
            return resp
        if self._direct_locker is not None:
            st = self._direct_locker.status()
            st["ok"] = True
            st["mode"] = "direct"
            return st
        return {
            "ok": False,
            "locked": False,
            "devices": [],
            "errors": [
                "El servicio keylock.service no está activo. "
                "Actívalo con: sudo systemctl enable --now keylock.service"
            ],
            "unlock_remaining": 0,
            "mode": "unavailable",
        }

    def lock(self, timeout_seconds: int = 0) -> dict:
        resp = self._send({"cmd": "lock", "timeout": int(timeout_seconds)})
        if resp is not None:
            return resp
        res = self._get_direct_locker().lock(timeout_seconds=timeout_seconds)
        res["ok"] = bool(res.get("locked"))
        res["mode"] = "direct"
        return res

    def unlock(self) -> dict:
        resp = self._send({"cmd": "unlock"})
        if resp is not None:
            return resp
        if self._direct_locker is not None:
            res = self._direct_locker.unlock()
            res["ok"] = True
            res["mode"] = "direct"
            return res
        return {"ok": True, "locked": False, "devices": [], "errors": [], "unlock_remaining": 0}

    def toggle(self, timeout_seconds: int = 0) -> dict:
        resp = self._send({"cmd": "toggle", "timeout": int(timeout_seconds)})
        if resp is not None:
            return resp
        locker = self._get_direct_locker()
        was_locked = locker.is_locked
        res = locker.toggle(timeout_seconds=timeout_seconds)
        res["ok"] = (not res.get("locked")) if was_locked else bool(res.get("locked"))
        res["mode"] = "direct"
        return res

    def list_keyboards(self) -> dict:
        resp = self._send({"cmd": "list"})
        if resp is not None:
            return resp
        try:
            kbs = [{"name": d.name, "path": d.event_path} for d in detect_keyboards()]
            return {"ok": True, "keyboards": kbs}
        except OSError as exc:
            return {"ok": False, "error": str(exc), "keyboards": []}
