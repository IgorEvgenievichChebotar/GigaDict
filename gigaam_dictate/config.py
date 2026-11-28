"""Конфигурация и пути приложения."""
from __future__ import annotations

import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import platformdirs

# GUI-приложения (pythonw / собранный exe) не имеют stderr, а tqdm из
# huggingface_hub пытается туда писать. Отключаем прогресс-бары.
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TQDM_DISABLE", "1")

log = logging.getLogger("gigadict")

APP_NAME = "GigaDict"

DEFAULT_CONFIG = {
    "hotkey": "ctrl_r",
    "mode": "hold",
    "insert_mode": "paste",
    "restore_clipboard": False,
    "device_index": None,
    "max_seconds": 120,
    "beep": False,
    "autostart": True,
    "linux_shortcut_set": False,
}


def base_dir() -> Path:
    """Папка для config.json и логов.

    В исходниках — папка проекта, в собранном приложении — пользовательская
    папка настроек ОС (AppData / ~/.config / ~/Library/Application Support).
    """
    env = os.environ.get("GIGADICT_HOME")
    if env:
        return Path(env).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return Path(platformdirs.user_config_dir(APP_NAME))
    return Path(__file__).resolve().parent.parent


def setup_logging(base: Path) -> None:
    root = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return
    logdir = base / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
    fh = RotatingFileHandler(logdir / "gigadict.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    root.setLevel(logging.INFO)
    if sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)


def load_config(base: Path) -> dict:
    path = base / "config.json"
    cfg = dict(DEFAULT_CONFIG)
    if path.exists():
        try:
            cfg.update(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            log.warning("Не удалось прочитать config.json, беру значения по умолчанию", exc_info=True)
    return cfg


def save_config(base: Path, cfg: dict) -> None:
    try:
        base.mkdir(parents=True, exist_ok=True)
        (base / "config.json").write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        log.warning("Не удалось сохранить config.json", exc_info=True)


def log_path(base: Path) -> Path:
    return base / "logs" / "gigadict.log"


def resource_dir() -> Path:
    """Папка с ресурсами (samples): рядом с исходниками или внутри сборки."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent
