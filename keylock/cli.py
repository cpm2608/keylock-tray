"""Punto de entrada de línea de comandos para KeyLock."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .client import KeyLockClient


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="keylock",
        description="Bloqueador completo de teclado con icono en la bandeja del sistema (GNOME y KDE).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--lock", action="store_true", help="Bloquea el teclado")
    parser.add_argument("--unlock", action="store_true", help="Desbloquea el teclado")
    parser.add_argument("--toggle", action="store_true", help="Alterna entre bloqueado y desbloqueado")
    parser.add_argument("--status", action="store_true", help="Muestra el estado actual")
    parser.add_argument("--list", action="store_true", help="Lista los teclados detectados")
    parser.add_argument(
        "--timeout",
        type=int,
        default=0,
        help="Desbloqueo automático en segundos (usar junto a --lock o --toggle)",
    )
    parser.add_argument(
        "--window",
        action="store_true",
        help="Muestra también la ventana de control flotante",
    )

    args = parser.parse_args(argv)
    client = KeyLockClient()

    if args.lock:
        res = client.lock(timeout_seconds=args.timeout)
        print("BLOQUEADO" if res.get("locked") else f"ERROR: {'; '.join(res.get('errors', []))}")
        return 0 if res.get("ok") else 1

    if args.unlock:
        res = client.unlock()
        print("DESBLOQUEADO" if not res.get("locked") else "ERROR")
        return 0 if res.get("ok") else 1

    if args.toggle:
        res = client.toggle(timeout_seconds=args.timeout)
        print("BLOQUEADO" if res.get("locked") else "DESBLOQUEADO")
        return 0 if res.get("ok") else 1

    if args.status:
        st = client.status()
        if not st.get("ok"):
            print(f"ERROR: {'; '.join(st.get('errors', []))}")
            return 1
        state = "BLOQUEADO" if st.get("locked") else "DESBLOQUEADO"
        rem = st.get("unlock_remaining", 0)
        if rem > 0:
            state += f" (desbloqueo en {rem}s)"
        print(state)
        return 0

    if args.list:
        res = client.list_keyboards()
        for kb in res.get("keyboards", []):
            print(f"{kb['path']}\t{kb['name']}")
        return 0 if res.get("ok") else 1

    # Por defecto: iniciar el icono de bandeja
    from .tray import KeyLockTrayApp

    app = KeyLockTrayApp(show_window=args.window)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
