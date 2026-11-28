"""Горячая клавиша: разбор, форматирование, пресеты."""
from __future__ import annotations

PRESETS = {
    "ctrl_r": "Right Ctrl",
    "ctrl_l": "Left Ctrl",
    "alt_r": "Right Alt",
    "alt_l": "Left Alt",
    "shift_r": "Right Shift",
    "shift_l": "Left Shift",
    "f8": "F8",
    "f9": "F9",
    "f10": "F10",
    "scroll_lock": "Scroll Lock",
    "pause": "Pause",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "page_up": "Page Up",
    "page_down": "Page Down",
    "caps_lock": "Caps Lock",
    "menu": "Menu",
}

EXTRA_NAMES = {
    "space": "Space",
    "tab": "Tab",
    "enter": "Enter",
    "backspace": "Backspace",
    "delete": "Delete",
    "esc": "Esc",
    "cmd_r": "Right Cmd",
    "cmd_l": "Left Cmd",
    "alt_gr": "AltGr",
    "compose": "Compose",
}


def parse(spec: str):
    """Строка из конфига → объект клавиши pynput."""
    from pynput import keyboard

    spec = (spec or "").strip().lower()
    if spec.startswith("vk") and spec[2:].isdigit():
        return keyboard.KeyCode.from_vk(int(spec[2:]))
    if hasattr(keyboard.Key, spec):
        return getattr(keyboard.Key, spec)
    if len(spec) == 1:
        return keyboard.KeyCode.from_char(spec)
    raise ValueError(f"Неизвестная клавиша: {spec!r}")


def to_spec(key) -> str | None:
    """Объект клавиши pynput → строка для конфига."""
    from pynput import keyboard

    if isinstance(key, keyboard.Key):
        return key.name
    if isinstance(key, keyboard.KeyCode):
        if key.char:
            return key.char.lower()
        if key.vk is not None:
            return f"vk{key.vk}"
    return None


def pretty(spec: str) -> str:
    spec = (spec or "").strip().lower()
    if "+" in spec:
        names = {
            "ctrl": "Ctrl",
            "control": "Ctrl",
            "alt": "Alt",
            "shift": "Shift",
            "super": "Super",
            "cmd": "Cmd",
            "win": "Win",
        }
        parts = []
        for part in spec.split("+"):
            part = part.strip()
            if part in names:
                parts.append(names[part])
            elif len(part) == 1:
                parts.append(part.upper())
            elif part in PRESETS:
                parts.append(PRESETS[part])
            elif part in EXTRA_NAMES:
                parts.append(EXTRA_NAMES[part])
            else:
                parts.append(part)
        return "+".join(parts)
    if spec in PRESETS:
        return PRESETS[spec]
    if spec in EXTRA_NAMES:
        return EXTRA_NAMES[spec]
    if spec.startswith("vk"):
        return f"клавиша {spec[2:]}"
    return spec.upper() if len(spec) == 1 else spec
