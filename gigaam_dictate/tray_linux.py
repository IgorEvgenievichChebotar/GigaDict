"""Linux-трей через StatusNotifierItem (SNI) + com.canonical.dbusmenu.

Работает с GNOME (расширение AppIndicator, включено в Ubuntu), KDE, XFCE,
Cinnamon и другими хостами. В отличие от XEmbed/pystray, иконка появляется
там же, где у Яндекс.Браузера и прочих приложений.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
import threading

from dbus_next import PropertyAccess, Variant
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, dbus_property, method, signal

log = logging.getLogger(__name__)

SEPARATOR = "- - - -"


def _pixmap(image):
    img = image.convert("RGBA")
    width, height = img.size
    data = bytearray()
    for r, g, b, a in img.getdata():
        data += bytes((a, r, g, b))
    return [[width, height, bytes(data)]]


class LinuxTray:
    """Минимальный аналог pystray.Icon для Linux."""

    def __init__(self, name, icon, title, menu):
        self._name = name
        self._icon = icon
        self._title = title or "GigaDict"
        self._menu = menu
        self._loop = None
        self._bus = None
        self._sni = None
        self._menu_iface = None
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._revision = 0
        self._next_id = 1
        self._ids = {}
        self._items = {}
        self._actions = {}
        self._nodes = {}
        self._dirty = set()
        self.on_activate = None
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._index(menu)

    # ---------- pystray-совместимый интерфейс ----------
    @property
    def icon(self):
        return self._icon

    @icon.setter
    def icon(self, value):
        self._icon = value
        self._emit(self._emit_icon)

    @property
    def title(self):
        return self._title

    @title.setter
    def title(self, value):
        self._title = value
        self._emit(self._emit_title)

    @property
    def visible(self):
        return True

    def update_menu(self):
        self._revision += 1
        self._dirty = set(self._ids.values()) | {0}
        self._emit(self._emit_layout)

    def notify(self, message, title="GigaDict"):
        if shutil.which("notify-send"):
            try:
                subprocess.run(
                    ["notify-send", "-a", "GigaDict", "-i", "gigadict", title, message],
                    check=False,
                    timeout=5,
                )
            except Exception:
                log.debug("notify-send не сработал", exc_info=True)

    def run(self):
        self._thread.start()
        self._ready.wait(15)
        self._stop.wait()

    def stop(self):
        self._stop.set()
        loop = self._loop
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)

    def activate(self):
        if self.on_activate is not None:
            try:
                self.on_activate()
            except Exception:
                log.exception("Ошибка обработки клика по трею")

    # ---------- меню ----------
    def _index(self, menu):
        for item in menu.items:
            menu_id = self._next_id
            self._next_id += 1
            self._ids[id(item)] = menu_id
            self._items[menu_id] = item
            self._dirty.add(menu_id)
            if item.text == SEPARATOR:
                continue
            action = getattr(item, "action", None) or getattr(item, "_action", None)
            if callable(action) and not hasattr(action, "items"):
                self._actions[menu_id] = action
            submenu = getattr(item, "submenu", None)
            if submenu is not None:
                self._index(submenu)

    def _node(self, item, depth):
        if item.text == SEPARATOR:
            return [self._ids[id(item)], {"type": Variant("s", "separator")}, []]

        props = {"label": Variant("s", item.text or "")}
        if not item.enabled:
            props["enabled"] = Variant("b", False)
        if not item.visible:
            props["visible"] = Variant("b", False)
        checked = item.checked
        if checked is not None:
            props["toggle-type"] = Variant("s", "radio" if item.radio else "checkmark")
            props["toggle-state"] = Variant("i", 1 if checked else 0)

        children = []
        submenu = getattr(item, "submenu", None)
        if submenu is not None:
            props["children-display"] = Variant("s", "submenu")
            if depth != 0:
                child_depth = -1 if depth < 0 else depth - 1
                children = [
                    Variant("(ia{sv}av)", self._node(child, child_depth))
                    for child in submenu.items
                ]
        node = [self._ids[id(item)], props, children]
        self._nodes[self._ids[id(item)]] = props
        return node

    def layout(self, parent_id, depth):
        self._dirty.discard(parent_id)
        self._nodes = {}
        if parent_id == 0:
            children = [
                Variant("(ia{sv}av)", self._node(item, depth)) for item in self._menu.items
            ]
            root_props = {"label": Variant("s", "GigaDict")}
            self._nodes[0] = root_props
            return [self._revision, [0, root_props, children]]

        item = self._items.get(parent_id)
        if item is None:
            return [self._revision, [parent_id, {"label": Variant("s", "")}, []]]
        return [self._revision, self._node(item, depth)]

    def menu_event(self, item_id, event_id):
        if event_id not in ("clicked", 0, "", None):
            return
        action = self._actions.get(item_id)
        if action is None:
            return
        try:
            action()
        except TypeError:
            action(self, None)
        except Exception:
            log.exception("Ошибка действия меню")

    # ---------- DBus ----------
    def _emit(self, fn):
        loop = self._loop
        if loop is not None and loop.is_running():
            try:
                loop.call_soon_threadsafe(fn)
            except Exception:
                pass

    def _emit_icon(self):
        if self._sni is None:
            return
        try:
            self._sni.NewIcon()
            self._sni.NewToolTip()
            self._sni.emit_properties_changed(
                {"IconPixmap": _pixmap(self._icon), "ToolTip": self._tooltip()}
            )
        except Exception:
            log.debug("Не удалось обновить иконку", exc_info=True)

    def _emit_title(self):
        if self._sni is None:
            return
        try:
            self._sni.NewTitle()
            self._sni.NewToolTip()
            self._sni.emit_properties_changed(
                {"Title": self._title, "ToolTip": self._tooltip()}
            )
        except Exception:
            log.debug("Не удалось обновить заголовок", exc_info=True)

    def _emit_layout(self):
        if self._menu_iface is not None:
            try:
                self._menu_iface.LayoutUpdated(self._revision, 0)
                self.layout(0, -1)
                updated = [[item_id, props] for item_id, props in self._nodes.items()]
                self._menu_iface.ItemsPropertiesUpdated(updated, [])
            except Exception:
                log.debug("Не удалось обновить меню", exc_info=True)

    def _tooltip(self):
        return ["", _pixmap(self._icon), self._title, ""]

    def _run_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._start())
            loop.run_forever()
        except Exception:
            log.warning("Трей: ошибка DBus", exc_info=True)
        finally:
            self._ready.set()
            try:
                loop.close()
            except Exception:
                pass

    async def _start(self):
        self._bus = await MessageBus().connect()
        self._sni = _StatusNotifierItem(self)
        self._menu_iface = _DBusMenu(self)
        self._bus.export("/StatusNotifierItem", self._sni)
        self._bus.export("/MenuBar", self._menu_iface)
        bus_name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        await self._bus.request_name(bus_name)
        self._name = bus_name
        self._ready.set()
        asyncio.create_task(self._register(bus_name))

    async def _register(self, bus_name):
        for attempt in range(10):
            try:
                introspection = await self._bus.introspect(
                    "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher"
                )
                obj = self._bus.get_proxy_object(
                    "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", introspection
                )
                iface = obj.get_interface("org.kde.StatusNotifierWatcher")
                await iface.call_register_status_notifier_item(bus_name)
                log.info("Трей зарегистрирован: %s", bus_name)
                return
            except Exception as ex:
                if attempt == 0:
                    log.debug("StatusNotifierWatcher недоступен: %s", ex)
                await asyncio.sleep(2)
        log.warning("StatusNotifierWatcher не найден — иконка трея не появится")


class _StatusNotifierItem(ServiceInterface):
    def __init__(self, tray: LinuxTray):
        super().__init__("org.kde.StatusNotifierItem")
        self.tray = tray

    @dbus_property(access=PropertyAccess.READ)
    def Category(self) -> "s":
        return "ApplicationStatus"

    @dbus_property(access=PropertyAccess.READ)
    def Id(self) -> "s":
        return "gigadict"

    @dbus_property(access=PropertyAccess.READ)
    def Title(self) -> "s":
        return self.tray.title

    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> "s":
        return "Active"

    @dbus_property(access=PropertyAccess.READ)
    def IconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def IconPixmap(self) -> "a(iiay)":
        return _pixmap(self.tray.icon)

    @dbus_property(access=PropertyAccess.READ)
    def OverlayIconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def OverlayIconPixmap(self) -> "a(iiay)":
        return []

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconPixmap(self) -> "a(iiay)":
        return []

    @dbus_property(access=PropertyAccess.READ)
    def AttentionMovieName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def ToolTip(self) -> "(sa(iiay)ss)":
        return self.tray._tooltip()

    @dbus_property(access=PropertyAccess.READ)
    def ItemIsMenu(self) -> "b":
        return True

    @dbus_property(access=PropertyAccess.READ)
    def Menu(self) -> "o":
        return "/MenuBar"

    @method()
    def ContextMenu(self, x: "i", y: "i"):
        return None

    @method()
    def Activate(self, x: "i", y: "i"):
        self.tray.activate()

    @method()
    def SecondaryActivate(self, x: "i", y: "i"):
        self.tray.activate()

    @method()
    def Scroll(self, delta: "i", orientation: "s"):
        return None

    @signal()
    def NewIcon(self):
        return []

    @signal()
    def NewStatus(self, status: "s"):
        return [status]

    @signal()
    def NewTitle(self):
        return []

    @signal()
    def NewToolTip(self):
        return []


class _DBusMenu(ServiceInterface):
    def __init__(self, tray: LinuxTray):
        super().__init__("com.canonical.dbusmenu")
        self.tray = tray

    @dbus_property(access=PropertyAccess.READ)
    def Version(self) -> "u":
        return 3

    @dbus_property(access=PropertyAccess.READ)
    def TextDirection(self) -> "s":
        return "ltr"

    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> "s":
        return "normal"

    @dbus_property(access=PropertyAccess.READ)
    def IconThemePath(self) -> "as":
        return []

    @method()
    def GetLayout(self, parentId: "i", recursionDepth: "i", propertyNames: "as") -> "u(ia{sv}av)":
        return self.tray.layout(parentId, recursionDepth)

    @method()
    def GetGroupProperties(self, ids: "ai", propertyNames: "as") -> "a(ia{sv})":
        self.tray.layout(0, -1)
        return [[item_id, self.tray._nodes.get(item_id, {})] for item_id in ids]

    @method()
    def GetProperty(self, id: "i", name: "s") -> "v":
        self.tray.layout(0, -1)
        return self.tray._nodes.get(id, {}).get(name, Variant("s", ""))

    @method()
    def Event(self, id: "i", eventId: "s", data: "v", timestamp: "u"):
        self.tray.menu_event(id, eventId)

    @method()
    def EventGroup(self, events: "a(isvu)"):
        for item_id, event_id, _data, _ts in events:
            self.tray.menu_event(item_id, event_id)

    @method()
    def AboutToShow(self, id: "i") -> "b":
        # True только для корня: подменю должны открываться (True для них
        # ломает раскрытие в GNOME). Корень обновляет подпись клавиши.
        return id == 0 and 0 in self.tray._dirty

    @method()
    def AboutToShowGroup(self, ids: "ai") -> "aiai":
        return ([[0]] if 0 in self.tray._dirty else [[]], [])

    @signal()
    def LayoutUpdated(self, revision: "u", parent: "i"):
        return [revision, parent]

    @signal()
    def ItemsPropertiesUpdated(self, updated: "a(ia{sv})", removed: "a(ias)"):
        return [updated, removed]
