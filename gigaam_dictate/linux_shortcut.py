"""Регистрация сочетания клавиш на Wayland через настройки GNOME."""
from __future__ import annotations

import ast
import logging
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import config as cfgmod

log = logging.getLogger(__name__)

BINDING = "<Control><Alt>g"
BINDING_TEXT = "Ctrl+Alt+G"
KEY_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/gigadict/"
SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
KEY_SCHEMA = f"{SCHEMA}.custom-keybinding:{KEY_PATH}"


def toggle_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--toggle"]
    return [sys.executable, str(Path(__file__).resolve().parent.parent / "run.pyw"), "--toggle"]


def _gsettings(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["gsettings", *args], capture_output=True, text=True, timeout=5, check=True
    )


def setup_shortcut(base, cfg: dict, notify) -> bool:
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    command = shlex.join(toggle_command())

    if "gnome" not in desktop and "unity" not in desktop:
        notify(f"Назначьте сочетание клавиш на команду: {command}")
        return False
    if not shutil.which("gsettings"):
        notify(f"gsettings не найден. Назначьте сочетание на команду: {command}")
        return False

    try:
        current_raw = _gsettings("get", SCHEMA, "custom-keybindings").stdout.strip()
        try:
            current = ast.literal_eval(current_raw)
        except Exception:
            current = []
        if not isinstance(current, list):
            current = []
        if KEY_PATH not in current:
            current.append(KEY_PATH)
            value = "[" + ", ".join(f"'{p}'" for p in current) + "]"
            _gsettings("set", SCHEMA, "custom-keybindings", value)

        _gsettings("set", KEY_SCHEMA, "name", "GigaDict")
        _gsettings("set", KEY_SCHEMA, "command", command)
        _gsettings("set", KEY_SCHEMA, "binding", BINDING)

        cfg["hotkey"] = "ctrl+alt+g"
        cfg["linux_shortcut_set"] = True
        cfgmod.save_config(base, cfg)
        notify(f"Назначено сочетание {BINDING_TEXT}. Запись — по этой клавише.")
        log.info("Wayland-сочетание назначено: %s -> %s", BINDING_TEXT, command)
        return True
    except Exception as ex:
        log.warning("Не удалось назначить сочетание: %s", ex)
        notify(
            f"Не удалось назначить автоматически. Настройки → Клавиатура → Свои сочетания: "
            f"команда «{command}», клавиша {BINDING_TEXT}."
        )
        return False
