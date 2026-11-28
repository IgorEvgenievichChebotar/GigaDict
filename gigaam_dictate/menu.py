"""Нейтральная модель меню (не зависит от pystray)."""
from __future__ import annotations


class MenuItem:
    def __init__(
        self,
        text,
        action=None,
        checked=None,
        radio=False,
        enabled=True,
        visible=True,
        default=False,
    ):
        self._text = text
        self._action = action
        self._checked = checked
        self.radio = radio
        self._enabled = enabled
        self._visible = visible
        self.default = default

    @staticmethod
    def _eval(value, item):
        return value(item) if callable(value) else value

    @property
    def text(self) -> str:
        value = self._eval(self._text, self)
        return value or ""

    @property
    def action(self):
        return self._action

    @property
    def submenu(self):
        return self._action if isinstance(self._action, Menu) else None

    @property
    def checked(self):
        if self._checked is None:
            return None
        return bool(self._eval(self._checked, self))

    @property
    def enabled(self) -> bool:
        return bool(self._eval(self._enabled, self))

    @property
    def visible(self) -> bool:
        return bool(self._eval(self._visible, self))


class Menu:
    SEPARATOR = MenuItem("- - - -", None)

    def __init__(self, *items):
        self._items = tuple(items)

    @property
    def items(self):
        return self._items


def to_pystray(menu: Menu):
    """Конвертация в pystray.Menu для Windows/macOS."""
    import pystray

    items = []
    for item in menu.items:
        if item is Menu.SEPARATOR:
            items.append(pystray.Menu.SEPARATOR)
            continue
        action = to_pystray(item.action) if isinstance(item.action, Menu) else item.action
        items.append(
            pystray.MenuItem(
                item._text,
                action,
                checked=item._checked,
                radio=item.radio,
                enabled=item._enabled,
                visible=item._visible,
                default=item.default,
            )
        )
    return pystray.Menu(*items)
