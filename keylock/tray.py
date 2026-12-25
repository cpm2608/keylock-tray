"""Aplicación de bandeja del sistema para KeyLock (GTK3 + StatusNotifierItem)."""

from __future__ import annotations

import os
import signal

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gtk

from . import ICON_DIR, __app_id__, __app_name__, __version__
from .client import KeyLockClient
from .sni import StatusNotifierTray, send_notification

# IDs del menú contextual
MENU_STATUS = 1
MENU_TOGGLE = 2
MENU_TIMER_SUB = 3
MENU_TIMER_5 = 31
MENU_TIMER_15 = 32
MENU_TIMER_30 = 33
MENU_KEYBOARDS = 4
MENU_WINDOW = 5
MENU_QUIT = 6


def _resolve_icon_dir() -> str:
    if os.path.isdir(ICON_DIR) and os.path.exists(os.path.join(ICON_DIR, "keylock-locked.svg")):
        return ICON_DIR
    local_dir = os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "icons")
    )
    return local_dir


def _fmt_duration(seconds: int) -> str:
    if seconds <= 0:
        return ""
    mins, secs = divmod(seconds, 60)
    if mins > 0:
        return f"{mins}m {secs:02d}s"
    return f"{secs}s"


class KeyLockTrayApp:
    def __init__(self, show_window: bool = False) -> None:
        self.icon_dir = _resolve_icon_dir()
        self.client = KeyLockClient()
        self._locked = False
        self._unlock_remaining = 0
        self._devices: list[dict] = []
        self._last_error: str | None = None
        self._window: Gtk.Window | None = None
        self._win_button: Gtk.Button | None = None
        self._win_status_label: Gtk.Label | None = None
        self._win_sub_label: Gtk.Label | None = None
        self._show_window_initially = show_window

        self.tray = StatusNotifierTray(
            app_id=__app_id__,
            icon_dir=self.icon_dir,
            on_activate=self.toggle_lock,
            menu_items_provider=self._build_menu_items,
            on_menu_action=self._handle_menu_action,
        )

    def run(self) -> int:
        signal.signal(signal.SIGINT, lambda *_: self.quit())
        signal.signal(signal.SIGTERM, lambda *_: self.quit())

        has_watcher = self.tray.start()
        self._sync_status()

        # Si el escritorio (ej. GNOME sin extensión AppIndicator) no tiene bandeja SNI,
        # mostrar una pequeña ventana flotante con botón de un solo clic.
        if self._show_window_initially or not has_watcher:
            self._show_control_window()

        GLib.timeout_add(1000, self._poll_status)
        Gtk.main()
        return 0

    def _poll_status(self) -> bool:
        self._sync_status()
        return True

    def _sync_status(self) -> None:
        st = self.client.status()
        self._locked = bool(st.get("locked", False))
        self._unlock_remaining = int(st.get("unlock_remaining", 0) or 0)
        self._devices = list(st.get("devices", []))
        errs = st.get("errors") or []
        self._last_error = errs[0] if (not st.get("ok") and errs) else None
        self._update_ui()

    def _update_ui(self) -> None:
        if self._locked:
            icon_name = "keylock-locked"
            if self._unlock_remaining > 0:
                rem = _fmt_duration(self._unlock_remaining)
                title = f"KeyLock — BLOQUEADO ({rem})"
            else:
                title = "KeyLock — Teclado BLOQUEADO"
            body = "Haz clic en el icono para desbloquear el teclado."
        else:
            icon_name = "keylock-unlocked"
            title = "KeyLock — Teclado DESBLOQUEADO"
            body = "Haz clic en el icono para bloquear el teclado."
            if self._last_error:
                body = self._last_error

        self.tray.update(icon_name=icon_name, tooltip_title=title, tooltip_body=body)

        if self._window is not None and self._win_button is not None:
            if self._locked:
                self._win_status_label.set_markup("<b>🔒 Teclado BLOQUEADO</b>")
                sub = "El teclado está protegido."
                if self._unlock_remaining > 0:
                    sub += f" Desbloqueo en {_fmt_duration(self._unlock_remaining)}."
                self._win_sub_label.set_text(sub)
                self._win_button.set_label("Desbloquear teclado")
                self._win_button.get_style_context().remove_class("suggested-action")
                self._win_button.get_style_context().add_class("destructive-action")
            else:
                self._win_status_label.set_markup("<b>🔓 Teclado DESBLOQUEADO</b>")
                self._win_sub_label.set_text(
                    self._last_error or "Haz clic para bloquear el teclado por completo."
                )
                self._win_button.set_label("Bloquear teclado")
                self._win_button.get_style_context().remove_class("destructive-action")
                self._win_button.get_style_context().add_class("suggested-action")

    def toggle_lock(self, timeout_seconds: int = 0) -> None:
        if self._locked and timeout_seconds == 0:
            res = self.client.unlock()
        elif timeout_seconds > 0:
            res = self.client.lock(timeout_seconds=timeout_seconds)
        else:
            res = self.client.toggle()

        self._locked = bool(res.get("locked", False))
        self._unlock_remaining = int(res.get("unlock_remaining", 0) or 0)
        self._devices = list(res.get("devices", []))
        errs = res.get("errors") or []
        self._last_error = errs[0] if (not res.get("ok") and errs) else None

        if not res.get("ok") and errs:
            send_notification(
                "KeyLock — No se pudo bloquear",
                errs[0],
                icon=os.path.join(self.icon_dir, "keylock.svg"),
            )
            self._update_ui()
            self._show_error_dialog(errs[0])
            return

        if self._locked:
            msg = "Haz clic en el icono de KeyLock para desbloquear."
            if timeout_seconds > 0:
                msg = f"Se desbloqueará automáticamente en {timeout_seconds // 60} min."
            send_notification(
                "Teclado bloqueado",
                msg,
                icon="keylock-locked",
            )
        else:
            send_notification(
                "Teclado desbloqueado",
                "Ya puedes escribir normalmente.",
                icon="keylock-unlocked",
            )
        self._update_ui()

    def _build_menu_items(self) -> list[dict]:
        if self._locked:
            status_lbl = "Estado: BLOQUEADO"
            if self._unlock_remaining > 0:
                status_lbl += f" ({_fmt_duration(self._unlock_remaining)})"
            toggle_lbl = "Desbloquear teclado"
            toggle_icon = "keylock-unlocked"
        else:
            status_lbl = "Estado: DESBLOQUEADO"
            toggle_lbl = "Bloquear teclado"
            toggle_icon = "keylock-locked"

        return [
            {"id": MENU_STATUS, "label": status_lbl, "enabled": False},
            {"id": 100, "type": "separator"},
            {"id": MENU_TOGGLE, "label": toggle_lbl, "icon": toggle_icon},
            {
                "id": MENU_TIMER_SUB,
                "label": "Bloquear con temporizador",
                "children": [
                    {"id": MENU_TIMER_5, "label": "5 minutos"},
                    {"id": MENU_TIMER_15, "label": "15 minutos"},
                    {"id": MENU_TIMER_30, "label": "30 minutos"},
                ],
            },
            {"id": 101, "type": "separator"},
            {"id": MENU_KEYBOARDS, "label": "Teclados detectados…"},
            {"id": MENU_WINDOW, "label": "Mostrar ventana de control"},
            {"id": 102, "type": "separator"},
            {"id": MENU_QUIT, "label": "Salir"},
        ]

    def _handle_menu_action(self, item_id: int) -> None:
        if item_id == MENU_TOGGLE:
            self.toggle_lock()
        elif item_id == MENU_TIMER_5:
            self.toggle_lock(timeout_seconds=5 * 60)
        elif item_id == MENU_TIMER_15:
            self.toggle_lock(timeout_seconds=15 * 60)
        elif item_id == MENU_TIMER_30:
            self.toggle_lock(timeout_seconds=30 * 60)
        elif item_id == MENU_KEYBOARDS:
            self._show_keyboards_dialog()
        elif item_id == MENU_WINDOW:
            self._show_control_window()
        elif item_id == MENU_QUIT:
            self.quit()

    def _show_control_window(self) -> None:
        if self._window is not None:
            self._window.present()
            return

        win = Gtk.Window(title=f"{__app_name__} v{__version__}")
        win.set_default_size(320, 140)
        win.set_border_width(16)
        win.set_resizable(False)
        win.set_keep_above(True)
        win.set_position(Gtk.WindowPosition.CENTER)

        app_icon = os.path.join(self.icon_dir, "keylock.svg")
        if os.path.exists(app_icon):
            try:
                win.set_icon_from_file(app_icon)
            except Exception:
                pass

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        win.add(vbox)

        self._win_status_label = Gtk.Label()
        self._win_status_label.set_halign(Gtk.Align.START)
        vbox.pack_start(self._win_status_label, False, False, 0)

        self._win_sub_label = Gtk.Label()
        self._win_sub_label.set_halign(Gtk.Align.START)
        self._win_sub_label.set_line_wrap(True)
        vbox.pack_start(self._win_sub_label, False, False, 0)

        self._win_button = Gtk.Button(label="Bloquear teclado")
        self._win_button.set_size_request(-1, 44)
        self._win_button.connect("clicked", lambda *_: self.toggle_lock())
        vbox.pack_start(self._win_button, False, False, 4)

        def _on_delete(_w, _e):
            if self.tray.has_watcher():
                win.hide()
                return True
            self.quit()
            return False

        win.connect("delete-event", _on_delete)
        self._window = win
        self._update_ui()
        win.show_all()

    def _show_keyboards_dialog(self) -> None:
        resp = self.client.list_keyboards()
        kbs = resp.get("keyboards", [])
        if kbs:
            lines = [f"• {kb['name']}  ({kb['path']})" for kb in kbs]
            msg = "\n".join(lines)
        else:
            msg = resp.get("error") or "No se detectaron teclados."

        dialog = Gtk.MessageDialog(
            transient_for=self._window,
            flags=0,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text="Teclados detectados",
        )
        dialog.format_secondary_text(msg)
        dialog.run()
        dialog.destroy()

    def _show_error_dialog(self, message: str) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self._window,
            flags=0,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK,
            text="No se pudo cambiar el estado del teclado",
        )
        dialog.format_secondary_text(message)
        dialog.run()
        dialog.destroy()

    def quit(self) -> None:
        # Nunca dejar el teclado bloqueado al salir de la app
        if self._locked:
            self.client.unlock()
        self.tray.stop()
        Gtk.main_quit()
