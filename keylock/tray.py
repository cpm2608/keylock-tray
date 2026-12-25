"""Aplicación de bandeja del sistema para KeyLock (GTK3 + StatusNotifierItem)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gtk

from . import ICON_DIR, __app_id__, __app_name__, __version__
from .client import KeyLockClient
from .config import (
    is_autostart_enabled,
    load_config,
    save_config,
    set_autostart_enabled,
)
from .sni import StatusNotifierTray, send_notification
from .updater import (
    RELEASES_PAGE_URL,
    check_for_updates,
    download_and_install_update,
)

# IDs del menú contextual
MENU_STATUS = 1
MENU_TOGGLE = 2
MENU_TIMER_SUB = 3
MENU_TIMER_5 = 31
MENU_TIMER_15 = 32
MENU_TIMER_30 = 33
MENU_KEYBOARDS = 4
MENU_WINDOW = 5
MENU_SETTINGS = 7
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
        self._config = load_config()
        self._locked = False
        self._unlock_remaining = 0
        self._devices: list[dict] = []
        self._last_error: str | None = None
        self._window: Gtk.Window | None = None
        self._win_button: Gtk.Button | None = None
        self._win_status_label: Gtk.Label | None = None
        self._win_sub_label: Gtk.Label | None = None
        self._settings_win: Gtk.Window | None = None
        self._upd_status_label: Gtk.Label | None = None
        self._upd_check_btn: Gtk.Button | None = None
        self._upd_install_btn: Gtk.Button | None = None
        self._upd_release_url: str = RELEASES_PAGE_URL
        self._upd_pending_asset: dict | None = None
        self._upd_pending_fmt: str = "unknown"
        self._checking_updates = False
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
        GLib.timeout_add_seconds(15, self._maybe_auto_check_updates)
        GLib.timeout_add_seconds(3600, self._maybe_auto_check_updates)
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
            {"id": MENU_SETTINGS, "label": "Configuración…"},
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
        elif item_id == MENU_SETTINGS:
            self._show_settings_window()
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

    def _show_settings_window(self) -> None:
        if self._settings_win is not None:
            self._settings_win.present()
            return

        win = Gtk.Window(title=f"Configuración — {__app_name__}")
        win.set_default_size(390, 230)
        win.set_border_width(18)
        win.set_resizable(False)
        win.set_position(Gtk.WindowPosition.CENTER)

        app_icon = os.path.join(self.icon_dir, "keylock.svg")
        if os.path.exists(app_icon):
            try:
                win.set_icon_from_file(app_icon)
            except Exception:
                pass

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        win.add(vbox)

        # Cabecera
        title_lbl = Gtk.Label()
        title_lbl.set_markup(f"<b>{__app_name__} v{__version__}</b>")
        title_lbl.set_halign(Gtk.Align.START)
        vbox.pack_start(title_lbl, False, False, 0)

        # Opción: Iniciar al arrancar el sistema
        start_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        start_lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        start_title = Gtk.Label(label="Iniciar al arrancar el sistema")
        start_title.set_halign(Gtk.Align.START)
        start_desc = Gtk.Label(
            label="Abrir el icono de KeyLock automáticamente al iniciar sesión."
        )
        start_desc.set_halign(Gtk.Align.START)
        start_desc.set_line_wrap(True)
        start_desc.get_style_context().add_class("dim-label")
        start_lbl_box.pack_start(start_title, False, False, 0)
        start_lbl_box.pack_start(start_desc, False, False, 0)

        start_switch = Gtk.Switch()
        start_switch.set_valign(Gtk.Align.CENTER)
        start_switch.set_active(is_autostart_enabled())

        def _on_start_toggled(sw: Gtk.Switch, _pspec) -> None:
            set_autostart_enabled(bool(sw.get_active()))

        start_switch.connect("notify::active", _on_start_toggled)
        start_row.pack_start(start_lbl_box, True, True, 0)
        start_row.pack_end(start_switch, False, False, 0)
        vbox.pack_start(start_row, False, False, 0)

        # Opción: Actualización automática
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        auto_title = Gtk.Label(label="Actualización automática")
        auto_title.set_halign(Gtk.Align.START)
        auto_desc = Gtk.Label(
            label="Comprobar nuevas versiones en GitHub automáticamente cada 24 h."
        )
        auto_desc.set_halign(Gtk.Align.START)
        auto_desc.set_line_wrap(True)
        auto_desc.get_style_context().add_class("dim-label")
        lbl_box.pack_start(auto_title, False, False, 0)
        lbl_box.pack_start(auto_desc, False, False, 0)

        auto_switch = Gtk.Switch()
        auto_switch.set_valign(Gtk.Align.CENTER)
        auto_switch.set_active(bool(self._config.get("auto_update", False)))

        def _on_auto_toggled(sw: Gtk.Switch, _pspec) -> None:
            self._config["auto_update"] = bool(sw.get_active())
            save_config(self._config)

        auto_switch.connect("notify::active", _on_auto_toggled)
        row.pack_start(lbl_box, True, True, 0)
        row.pack_end(auto_switch, False, False, 0)
        vbox.pack_start(row, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        vbox.pack_start(sep, False, False, 2)

        # Estado de actualizaciones
        self._upd_status_label = Gtk.Label(
            label=f"Versión instalada: v{__version__}"
        )
        self._upd_status_label.set_halign(Gtk.Align.START)
        self._upd_status_label.set_line_wrap(True)
        vbox.pack_start(self._upd_status_label, False, False, 0)

        # Botones de acción
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._upd_check_btn = Gtk.Button(label="Buscar actualizaciones")
        self._upd_check_btn.connect(
            "clicked", lambda *_: self._start_update_check(interactive=True)
        )
        btn_row.pack_start(self._upd_check_btn, False, False, 0)

        self._upd_install_btn = Gtk.Button(label="Instalar actualización")
        self._upd_install_btn.get_style_context().add_class("suggested-action")
        self._upd_install_btn.connect("clicked", self._on_install_update_clicked)
        self._upd_install_btn.set_no_show_all(True)
        self._upd_install_btn.hide()
        btn_row.pack_start(self._upd_install_btn, False, False, 0)

        open_btn = Gtk.Button(label="Ver en GitHub")
        open_btn.connect("clicked", lambda *_: webbrowser.open(self._upd_release_url))
        btn_row.pack_end(open_btn, False, False, 0)
        vbox.pack_start(btn_row, False, False, 0)

        def _on_destroy(_w) -> None:
            self._settings_win = None
            self._upd_status_label = None
            self._upd_check_btn = None
            self._upd_install_btn = None

        win.connect("destroy", _on_destroy)
        self._settings_win = win
        win.show_all()

    def _maybe_auto_check_updates(self) -> bool:
        if not self._config.get("auto_update", False):
            return True
        interval_sec = max(1, int(self._config.get("check_interval_hours", 24))) * 3600
        last_check = float(self._config.get("last_check", 0.0) or 0.0)
        if time.time() - last_check >= interval_sec:
            self._start_update_check(interactive=False)
        return True

    def _start_update_check(self, interactive: bool) -> None:
        if self._checking_updates:
            return
        self._checking_updates = True
        if interactive and self._upd_status_label is not None:
            self._upd_status_label.set_text("Buscando actualizaciones en GitHub…")
        if interactive and self._upd_check_btn is not None:
            self._upd_check_btn.set_sensitive(False)
        if interactive and self._upd_install_btn is not None:
            self._upd_install_btn.hide()

        def _worker() -> None:
            result = check_for_updates(__version__)
            GLib.idle_add(self._on_update_check_done, result, interactive)

        threading.Thread(target=_worker, daemon=True, name="keylock-updater").start()

    def _on_update_check_done(self, result: dict, interactive: bool) -> bool:
        self._checking_updates = False
        if result.get("ok"):
            self._config["last_check"] = time.time()
            save_config(self._config)
            self._upd_release_url = str(result.get("release_url") or RELEASES_PAGE_URL)

        if self._upd_check_btn is not None:
            self._upd_check_btn.set_sensitive(True)

        if not result.get("ok"):
            if interactive and self._upd_status_label is not None:
                self._upd_status_label.set_text(
                    result.get("error") or "No se pudo comprobar actualizaciones."
                )
            return False

        latest = str(result.get("latest_version", ""))
        has_update = bool(result.get("has_update", False))
        asset = result.get("asset")
        pkg_fmt = str(result.get("package_format", "unknown"))

        if has_update:
            self._upd_pending_asset = asset
            self._upd_pending_fmt = pkg_fmt
            if self._upd_status_label is not None:
                self._upd_status_label.set_markup(
                    f"<b>Nueva versión disponible:</b> v{latest} (actual: v{__version__})"
                )
            if self._upd_install_btn is not None:
                if asset is not None:
                    self._upd_install_btn.set_label(f"Instalar v{latest} (.{pkg_fmt})")
                    self._upd_install_btn.show()
                else:
                    self._upd_install_btn.hide()

            last_notified = str(self._config.get("last_notified_version", ""))
            if not interactive and last_notified != latest:
                self._config["last_notified_version"] = latest
                save_config(self._config)
                send_notification(
                    f"KeyLock v{latest} disponible",
                    "Abre Configuración desde el icono de la bandeja para actualizar.",
                    icon="keylock",
                )
        else:
            self._upd_pending_asset = None
            if self._upd_status_label is not None:
                self._upd_status_label.set_text(
                    f"KeyLock está actualizado (v{__version__})."
                )
            if self._upd_install_btn is not None:
                self._upd_install_btn.hide()

        return False

    def _on_install_update_clicked(self, _btn: Gtk.Button) -> None:
        if not self._upd_pending_asset or self._upd_pending_fmt not in ("deb", "rpm"):
            return
        asset = self._upd_pending_asset
        pkg_fmt = self._upd_pending_fmt

        if self._upd_install_btn is not None:
            self._upd_install_btn.set_sensitive(False)
        if self._upd_check_btn is not None:
            self._upd_check_btn.set_sensitive(False)
        if self._upd_status_label is not None:
            self._upd_status_label.set_text("Descargando e instalando actualización…")

        def _worker() -> None:
            res = download_and_install_update(asset, pkg_fmt)
            GLib.idle_add(self._on_install_update_done, res)

        threading.Thread(target=_worker, daemon=True, name="keylock-installer").start()

    def _on_install_update_done(self, res: dict) -> bool:
        if self._upd_check_btn is not None:
            self._upd_check_btn.set_sensitive(True)
        if self._upd_install_btn is not None:
            self._upd_install_btn.set_sensitive(True)

        if res.get("ok"):
            if self._upd_install_btn is not None:
                self._upd_install_btn.hide()
            if self._upd_status_label is not None:
                self._upd_status_label.set_markup(
                    "<b>Actualización instalada.</b> Reiniciando KeyLock…"
                )
            send_notification(
                "KeyLock actualizado",
                "Reiniciando la aplicación…",
                icon="keylock",
            )
            GLib.timeout_add(600, self._restart_app)
        else:
            if self._upd_status_label is not None:
                self._upd_status_label.set_text(
                    res.get("error") or "No se pudo instalar la actualización."
                )
        return False

    def _restart_app(self) -> bool:
        if self._locked:
            self.client.unlock()
        self.tray.stop()
        cmd = (
            ["/usr/bin/keylock"]
            if os.path.exists("/usr/bin/keylock")
            else [sys.executable, "-m", "keylock.cli"]
        )
        try:
            subprocess.Popen(
                cmd,
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        Gtk.main_quit()
        return False

    def quit(self) -> None:
        # Nunca dejar el teclado bloqueado al salir de la app
        if self._locked:
            self.client.unlock()
        self.tray.stop()
        Gtk.main_quit()
