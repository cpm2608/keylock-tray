"""Servicio privilegiado de KeyLock.

Escucha en un socket Unix (/run/keylock/control.sock) y ejecuta únicamente
operaciones fijas de bloqueo/desbloqueo de teclados mediante EVIOCGRAB.
Verifica el UID del cliente usando SO_PEERCRED.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import struct
import sys

from . import SOCKET_PATH
from .devices import KeyboardLocker, detect_keyboards

MAX_REQUEST_SIZE = 4096


def _get_peer_uid(conn: socket.socket) -> int:
    """Obtiene el UID real del proceso conectado usando SO_PEERCRED."""
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _pid, uid, _gid = struct.unpack("3i", creds)
    return uid


def _is_uid_allowed(uid: int) -> bool:
    """Permite root y usuarios de escritorio locales (UID >= 1000)."""
    return uid == 0 or uid >= 1000


def _handle_command(locker: KeyboardLocker, req: dict) -> dict:
    cmd = str(req.get("cmd", "")).strip().lower()
    timeout = int(req.get("timeout", 0) or 0)
    if timeout < 0:
        timeout = 0
    if timeout > 86400:
        timeout = 86400

    if cmd == "status":
        res = locker.status()
        res["ok"] = True
        return res
    if cmd == "lock":
        res = locker.lock(timeout_seconds=timeout)
        res["ok"] = bool(res.get("locked"))
        return res
    if cmd == "unlock":
        res = locker.unlock()
        res["ok"] = True
        return res
    if cmd == "toggle":
        was_locked = locker.is_locked
        res = locker.toggle(timeout_seconds=timeout)
        res["ok"] = (not res.get("locked")) if was_locked else bool(res.get("locked"))
        return res
    if cmd == "list":
        try:
            kbs = [
                {"name": d.name, "path": d.event_path}
                for d in detect_keyboards()
            ]
            return {"ok": True, "keyboards": kbs}
        except OSError as exc:
            return {"ok": False, "error": str(exc), "keyboards": []}
    if cmd == "ping":
        return {"ok": True, "pong": True}

    return {"ok": False, "error": f"Comando desconocido: {cmd}"}


def run_daemon(socket_path: str = SOCKET_PATH) -> int:
    run_dir = os.path.dirname(socket_path)
    os.makedirs(run_dir, mode=0o755, exist_ok=True)

    if os.path.exists(socket_path):
        try:
            os.unlink(socket_path)
        except OSError as exc:
            print(f"Error limpiando socket previo {socket_path}: {exc}", file=sys.stderr)
            return 1

    locker = KeyboardLocker()
    running = True

    def _shutdown(_signum, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(socket_path)
    # Accesible a usuarios locales; _is_uid_allowed() filtra por SO_PEERCRED.
    os.chmod(socket_path, 0o666)
    server.listen(16)
    server.settimeout(0.5)

    try:
        while running:
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            except OSError:
                if not running:
                    break
                continue

            with conn:
                conn.settimeout(2.0)
                try:
                    uid = _get_peer_uid(conn)
                    if not _is_uid_allowed(uid):
                        resp = {"ok": False, "error": "Usuario no autorizado."}
                    else:
                        raw = conn.recv(MAX_REQUEST_SIZE)
                        if not raw:
                            continue
                        req = json.loads(raw.decode("utf-8"))
                        if not isinstance(req, dict):
                            resp = {"ok": False, "error": "Petición inválida."}
                        else:
                            resp = _handle_command(locker, req)
                except Exception as exc:
                    resp = {"ok": False, "error": str(exc)}

                try:
                    conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
                except OSError:
                    pass
    finally:
        # Liberar siempre los teclados antes de salir
        locker.unlock()
        server.close()
        try:
            os.unlink(socket_path)
        except OSError:
            pass

    return 0


def main() -> int:
    return run_daemon()


if __name__ == "__main__":
    raise SystemExit(main())
