"""Implementación nativa de org.kde.StatusNotifierItem + com.canonical.dbusmenu vía Gio.DBus.

Funciona de forma nativa en KDE Plasma y en GNOME (con AppIndicator/KStatusNotifierItem,
incluido por defecto en Ubuntu). No requiere libayatana-appindicator ni python3-dbus.
Con ItemIsMenu = False, un solo clic izquierdo invoca Activate() para bloquear o desbloquear.
"""

from __future__ import annotations

import os
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
try:
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except Exception:
    GdkPixbuf = None  # type: ignore

from gi.repository import Gio, GLib

SNI_ITEM_PATH = "/StatusNotifierItem"
SNI_MENU_PATH = "/MenuBar"
SNI_WATCHER_NAME = "org.kde.StatusNotifierWatcher"
SNI_WATCHER_PATH = "/StatusNotifierWatcher"
SNI_WATCHER_IFACE = "org.kde.StatusNotifierWatcher"

SNI_ITEM_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>

    <method name="ContextMenu">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="Activate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="Scroll">
      <arg name="delta" type="i" direction="in"/>
      <arg name="orientation" type="s" direction="in"/>
    </method>

    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewAttentionIcon"/>
    <signal name="NewOverlayIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus">
      <arg name="status" type="s"/>
    </signal>
  </interface>
</node>
"""

DBUSMENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>

    <method name="GetLayout">
      <arg name="parentId" type="i" direction="in"/>
      <arg name="recursionDepth" type="i" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="revision" type="u" direction="out"/>
      <arg name="layout" type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="properties" type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg name="id" type="i" direction="in"/>
      <arg name="name" type="s" direction="in"/>
      <arg name="value" type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg name="id" type="i" direction="in"/>
      <arg name="eventId" type="s" direction="in"/>
      <arg name="data" type="v" direction="in"/>
      <arg name="timestamp" type="u" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg name="events" type="a(isvu)" direction="in"/>
      <arg name="idErrors" type="ai" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg name="id" type="i" direction="in"/>
      <arg name="needUpdate" type="b" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="updatesNeeded" type="ai" direction="out"/>
      <arg name="idErrors" type="ai" direction="out"/>
    </method>

    <signal name="ItemsPropertiesUpdated">
      <arg name="updatedProps" type="a(ia{sv})"/>
      <arg name="removedProps" type="a(ias)"/>
    </signal>
    <signal name="LayoutUpdated">
      <arg name="revision" type="u"/>
      <arg name="parent" type="i"/>
    </signal>
    <signal name="ItemActivationRequested">
      <arg name="id" type="i"/>
      <arg name="timestamp" type="u"/>
    </signal>
  </interface>
</node>
"""


def _svg_to_argb_pixmap(svg_path: str, size: int = 32) -> list[tuple[int, int, bytes]]:
    """Convierte un archivo SVG a formato IconPixmap ARGB32 (big-endian) de SNI."""
    if GdkPixbuf is None or not os.path.exists(svg_path):
        return []
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(svg_path, size, size, True)
        if not pixbuf.get_has_alpha():
            pixbuf = pixbuf.add_alpha(False, 0, 0, 0)
        width = pixbuf.get_width()
        height = pixbuf.get_height()
        rowstride = pixbuf.get_rowstride()
        pixels = pixbuf.get_pixels()
        out = bytearray(width * height * 4)
        idx = 0
        for y in range(height):
            row_start = y * rowstride
            for x in range(width):
                p = row_start + x * 4
                r = pixels[p]
                g = pixels[p + 1]
                b = pixels[p + 2]
                a = pixels[p + 3]
                out[idx] = a
                out[idx + 1] = r
                out[idx + 2] = g
                out[idx + 3] = b
                idx += 4
        return [(width, height, bytes(out))]
    except Exception:
        return []


def send_notification(summary: str, body: str, icon: str = "keylock") -> None:
    """Envía una notificación de escritorio vía org.freedesktop.Notifications."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call(
            "org.freedesktop.Notifications",
            "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications",
            "Notify",
            GLib.Variant(
                "(susssasa{sv}i)",
                (
                    "KeyLock",
                    0,
                    icon,
                    summary,
                    body,
                    [],
                    {},
                    2500,
                ),
            ),
            None,
            Gio.DBusCallFlags.NONE,
            1500,
            None,
            None,
        )
    except Exception:
        pass


class StatusNotifierTray:
    """Icono en la bandeja del sistema (GNOME + KDE) con clic izquierdo directo."""

    def __init__(
        self,
        app_id: str,
        icon_dir: str,
        on_activate: Callable[[], None],
        menu_items_provider: Callable[[], list[dict]],
        on_menu_action: Callable[[int], None],
    ) -> None:
        self.app_id = app_id
        self.icon_dir = icon_dir
        self._on_activate = on_activate
        self._menu_items_provider = menu_items_provider
        self._on_menu_action = on_menu_action

        self._bus: Gio.DBusConnection | None = None
        self._item_reg_id = 0
        self._menu_reg_id = 0
        self._name_owner_id = 0
        self._watcher_watch_id = 0
        self._revision = 1
        self._bus_name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"

        self._title = "KeyLock"
        self._icon_name = "keylock-unlocked"
        self._tooltip_title = "KeyLock — Teclado DESBLOQUEADO"
        self._tooltip_body = "Haz clic para bloquear el teclado"
        self._pixmap_cache: dict[str, list[tuple[int, int, bytes]]] = {}

    def _get_pixmap(self, icon_name: str) -> list[tuple[int, int, bytes]]:
        if icon_name not in self._pixmap_cache:
            svg_path = os.path.join(self.icon_dir, f"{icon_name}.svg")
            self._pixmap_cache[icon_name] = _svg_to_argb_pixmap(svg_path, 32)
        return self._pixmap_cache[icon_name]

    def has_watcher(self) -> bool:
        """Indica si existe un StatusNotifierWatcher activo en la sesión."""
        if self._bus is None:
            return False
        try:
            res = self._bus.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "NameHasOwner",
                GLib.Variant("(s)", (SNI_WATCHER_NAME,)),
                GLib.VariantType("(b)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return bool(res.unpack()[0])
        except Exception:
            return False

    def start(self) -> bool:
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except Exception:
            return False

        item_info = Gio.DBusNodeInfo.new_for_xml(SNI_ITEM_XML)
        menu_info = Gio.DBusNodeInfo.new_for_xml(DBUSMENU_XML)

        self._item_reg_id = self._bus.register_object(
            SNI_ITEM_PATH,
            item_info.interfaces[0],
            self._handle_item_method,
            self._handle_item_get_prop,
            None,
        )
        self._menu_reg_id = self._bus.register_object(
            SNI_MENU_PATH,
            menu_info.interfaces[0],
            self._handle_menu_method,
            self._handle_menu_get_prop,
            None,
        )

        self._name_owner_id = Gio.bus_own_name_on_connection(
            self._bus,
            self._bus_name,
            Gio.BusNameOwnerFlags.NONE,
            None,
            None,
        )

        # Registrarse cuando el watcher aparezca o se reinicie (ej. reinicio de Plasma/Shell)
        self._watcher_watch_id = Gio.bus_watch_name_on_connection(
            self._bus,
            SNI_WATCHER_NAME,
            Gio.BusNameWatcherFlags.NONE,
            lambda *_args: self._register_with_watcher(),
            None,
        )

        return self.has_watcher()

    def stop(self) -> None:
        if self._watcher_watch_id:
            Gio.bus_unwatch_name(self._watcher_watch_id)
            self._watcher_watch_id = 0
        if self._name_owner_id:
            Gio.bus_unown_name(self._name_owner_id)
            self._name_owner_id = 0
        if self._bus is not None:
            if self._item_reg_id:
                self._bus.unregister_object(self._item_reg_id)
                self._item_reg_id = 0
            if self._menu_reg_id:
                self._bus.unregister_object(self._menu_reg_id)
                self._menu_reg_id = 0

    def _register_with_watcher(self) -> None:
        if self._bus is None:
            return
        try:
            self._bus.call(
                SNI_WATCHER_NAME,
                SNI_WATCHER_PATH,
                SNI_WATCHER_IFACE,
                "RegisterStatusNotifierItem",
                GLib.Variant("(s)", (self._bus_name,)),
                None,
                Gio.DBusCallFlags.NONE,
                2000,
                None,
                None,
            )
        except Exception:
            pass

    def update(self, icon_name: str, tooltip_title: str, tooltip_body: str) -> None:
        icon_changed = icon_name != self._icon_name
        tooltip_changed = (
            tooltip_title != self._tooltip_title or tooltip_body != self._tooltip_body
        )
        if not icon_changed and not tooltip_changed:
            return

        self._icon_name = icon_name
        self._tooltip_title = tooltip_title
        self._tooltip_body = tooltip_body
        self._revision += 1

        if self._bus is None:
            return
        try:
            if icon_changed:
                self._bus.emit_signal(
                    None,
                    SNI_ITEM_PATH,
                    "org.kde.StatusNotifierItem",
                    "NewIcon",
                    None,
                )
            if tooltip_changed:
                self._bus.emit_signal(
                    None,
                    SNI_ITEM_PATH,
                    "org.kde.StatusNotifierItem",
                    "NewToolTip",
                    None,
                )
            # Solo emitir LayoutUpdated cuando realmente cambia el estado para
            # no cerrar el menú ni los submenús mientras el usuario navega.
            if icon_changed:
                self._bus.emit_signal(
                    None,
                    SNI_MENU_PATH,
                    "com.canonical.dbusmenu",
                    "LayoutUpdated",
                    GLib.Variant("(ui)", (self._revision, 0)),
                )
        except Exception:
            pass

    # --- StatusNotifierItem handlers ---

    def _handle_item_method(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _obj_path: str,
        _iface: str,
        method_name: str,
        _params: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method_name in ("Activate", "SecondaryActivate"):
            GLib.idle_add(self._on_activate)
        invocation.return_value(None)

    def _handle_item_get_prop(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _obj_path: str,
        _iface: str,
        prop_name: str,
    ) -> GLib.Variant:
        if prop_name == "Category":
            return GLib.Variant("s", "SystemServices")
        if prop_name == "Id":
            return GLib.Variant("s", self.app_id)
        if prop_name == "Title":
            return GLib.Variant("s", self._title)
        if prop_name == "Status":
            return GLib.Variant("s", "Active")
        if prop_name == "WindowId":
            return GLib.Variant("i", 0)
        if prop_name == "IconThemePath":
            return GLib.Variant("s", self.icon_dir)
        if prop_name == "IconName":
            return GLib.Variant("s", self._icon_name)
        if prop_name == "IconPixmap":
            return GLib.Variant("a(iiay)", self._get_pixmap(self._icon_name))
        if prop_name in ("OverlayIconName", "AttentionIconName", "AttentionMovieName"):
            return GLib.Variant("s", "")
        if prop_name in ("OverlayIconPixmap", "AttentionIconPixmap"):
            return GLib.Variant("a(iiay)", [])
        if prop_name == "ToolTip":
            return GLib.Variant(
                "(sa(iiay)ss)",
                (self._icon_name, [], self._tooltip_title, self._tooltip_body),
            )
        if prop_name == "ItemIsMenu":
            # False => clic izquierdo dispara Activate() directamente
            return GLib.Variant("b", False)
        if prop_name == "Menu":
            return GLib.Variant("o", SNI_MENU_PATH)
        return GLib.Variant("s", "")

    # --- com.canonical.dbusmenu handlers ---

    def _build_item_props(self, item: dict) -> dict[str, GLib.Variant]:
        if item.get("type") == "separator":
            return {"type": GLib.Variant("s", "separator"), "visible": GLib.Variant("b", True)}
        props: dict[str, GLib.Variant] = {
            "label": GLib.Variant("s", str(item.get("label", ""))),
            "enabled": GLib.Variant("b", bool(item.get("enabled", True))),
            "visible": GLib.Variant("b", bool(item.get("visible", True))),
        }
        if item.get("icon"):
            props["icon-name"] = GLib.Variant("s", str(item["icon"]))
        if item.get("children"):
            props["children-display"] = GLib.Variant("s", "submenu")
        return props

    def _build_node_tuple(self, item: dict, depth: int = -1) -> tuple:
        item_id = int(item["id"])
        props = self._build_item_props(item)
        if depth == 0:
            children: list[GLib.Variant] = []
        else:
            next_depth = -1 if depth < 0 else depth - 1
            children = [
                GLib.Variant("(ia{sv}av)", self._build_node_tuple(ch, next_depth))
                for ch in item.get("children", [])
            ]
        return (item_id, props, children)

    def _build_node(self, item: dict, depth: int = -1) -> GLib.Variant:
        return GLib.Variant("(ia{sv}av)", self._build_node_tuple(item, depth))

    def _find_item(self, items: list[dict], target_id: int) -> dict | None:
        for item in items:
            if int(item["id"]) == target_id:
                return item
            found = self._find_item(item.get("children", []), target_id)
            if found is not None:
                return found
        return None

    def _handle_menu_method(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _obj_path: str,
        _iface: str,
        method_name: str,
        params: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        items = self._menu_items_provider()

        if method_name == "GetLayout":
            parent_id, depth, _prop_names = params.unpack()
            if parent_id == 0:
                if depth == 0:
                    children = []
                else:
                    next_depth = -1 if depth < 0 else depth - 1
                    children = [self._build_node(it, next_depth) for it in items]
                root_tuple = (
                    0,
                    {"children-display": GLib.Variant("s", "submenu")},
                    children,
                )
            else:
                node = self._find_item(items, parent_id)
                root_tuple = (
                    self._build_node_tuple(node, depth)
                    if node is not None
                    else (parent_id, {}, [])
                )
            invocation.return_value(GLib.Variant("(u(ia{sv}av))", (self._revision, root_tuple)))
            return

        if method_name == "GetGroupProperties":
            ids, _prop_names = params.unpack()
            result = []
            for iid in ids:
                node = self._find_item(items, iid)
                if node is not None:
                    result.append((iid, self._build_item_props(node)))
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (result,)))
            return

        if method_name == "GetProperty":
            iid, prop_name = params.unpack()
            node = self._find_item(items, iid)
            val = self._build_item_props(node).get(prop_name) if node else None
            if val is None:
                val = GLib.Variant("s", "")
            invocation.return_value(GLib.Variant("(v)", (val,)))
            return

        if method_name == "Event":
            iid, event_id, _data, _ts = params.unpack()
            if event_id == "clicked":
                GLib.idle_add(self._on_menu_action, int(iid))
            invocation.return_value(None)
            return

        if method_name == "EventGroup":
            events = params.unpack()[0]
            for iid, event_id, _data, _ts in events:
                if event_id == "clicked":
                    GLib.idle_add(self._on_menu_action, int(iid))
            invocation.return_value(GLib.Variant("(ai)", ([],)))
            return

        if method_name == "AboutToShow":
            # El layout completo ya se entrega en GetLayout; devolver False evita
            # que libdbusmenu/AppIndicator reinicie o cierre el submenú al abrirlo.
            invocation.return_value(GLib.Variant("(b)", (False,)))
            return

        if method_name == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
            return

        invocation.return_value(None)

    def _handle_menu_get_prop(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _obj_path: str,
        _iface: str,
        prop_name: str,
    ) -> GLib.Variant:
        if prop_name == "Version":
            return GLib.Variant("u", 3)
        if prop_name == "TextDirection":
            return GLib.Variant("s", "ltr")
        if prop_name == "Status":
            return GLib.Variant("s", "normal")
        if prop_name == "IconThemePath":
            return GLib.Variant("as", [self.icon_dir])
        return GLib.Variant("s", "")
