"""Linux: приоритетная вставка текста.

1. Прямо в активное поле: текст пишется в оба буфера (Wayland и X11),
   затем Ctrl+V через виртуальную клавиатуру /dev/uinput (работает в Wayland).
2. Если инъекция недоступна — текст в буфере + уведомление «нажмите Ctrl+V».
3. Если буфер недоступен — уведомление с распознанным текстом.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time

log = logging.getLogger(__name__)


def _wayland() -> bool:
    session = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
    if session:
        return session == "wayland"
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def _backends() -> list[str]:
    """Все доступные буферы: пишем в оба, чтобы X11 и Wayland видели текст."""
    out: list[str] = []

    def add(name: str) -> None:
        if name not in out:
            out.append(name)

    if _wayland():
        if shutil.which("wl-copy") and shutil.which("wl-paste"):
            add("wl")
        if shutil.which("xclip"):
            add("xclip")
        if shutil.which("xsel"):
            add("xsel")
    else:
        if shutil.which("xclip"):
            add("xclip")
        if shutil.which("xsel"):
            add("xsel")
        if shutil.which("wl-copy") and shutil.which("wl-paste"):
            add("wl")
    return out


def _notify(message: str) -> None:
    if shutil.which("notify-send"):
        try:
            subprocess.run(
                ["notify-send", "-a", "GigaDict", "-i", "gigadict", "GigaDict", message],
                check=False,
                timeout=5,
            )
            return
        except Exception:
            pass
    log.info("Уведомление: %s", message)


def _copy_with(backend: str, text: str) -> None:
    data = text.encode("utf-8")
    if backend == "wl":
        subprocess.run(["wl-copy"], input=data, check=True)
    elif backend == "xclip":
        subprocess.run(["xclip", "-selection", "clipboard"], input=data, check=True)
    elif backend == "xsel":
        subprocess.run(["xsel", "--clipboard", "--input"], input=data, check=True)
    else:
        raise RuntimeError(f"Неизвестный буфер: {backend}")


def _read_with(backend: str) -> str:
    if backend == "wl":
        cmd = ["wl-paste", "-n"]
    elif backend == "xclip":
        cmd = ["xclip", "-selection", "clipboard", "-o"]
    elif backend == "xsel":
        cmd = ["xsel", "--clipboard", "--output"]
    else:
        raise RuntimeError(f"Неизвестный буфер: {backend}")
    res = subprocess.run(cmd, capture_output=True, check=True)
    return res.stdout.decode("utf-8", errors="replace")


def _copy(text: str) -> None:
    backends = _backends()
    if not backends:
        raise RuntimeError("Нужен wl-copy, xclip или xsel")
    _copy_with(backends[0], text)


def _read() -> str:
    backends = _backends()
    if not backends:
        raise RuntimeError("Буфер обмена недоступен")
    return _read_with(backends[0])


def _paste() -> bool:
    # Своя виртуальная клавиатура: работает и в Wayland, и в X11.
    try:
        from .. import uinput_keys

        if uinput_keys.available() and uinput_keys.paste():
            return True
    except Exception:
        log.debug("uinput-вставка не удалась", exc_info=True)

    if shutil.which("wtype"):
        if subprocess.run(["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"], capture_output=True).returncode == 0:
            return True
    if shutil.which("ydotool"):
        if subprocess.run(["ydotool", "key", "29:1", "47:1", "47:0", "29:0"], capture_output=True).returncode == 0:
            return True
    if shutil.which("xdotool") and not _wayland():
        if subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+v"], capture_output=True).returncode == 0:
            return True
    if not _wayland():
        try:
            from pynput.keyboard import Controller, Key

            kb = Controller()
            with kb.pressed(Key.ctrl):
                kb.press("v")
                kb.release("v")
            return True
        except Exception:
            pass
    return False


def _type(text: str) -> bool:
    if shutil.which("wtype"):
        if subprocess.run(["wtype", "--", text], capture_output=True).returncode == 0:
            return True
    if shutil.which("ydotool"):
        if subprocess.run(
            ["ydotool", "type", "--file", "-"], input=text.encode("utf-8"), capture_output=True
        ).returncode == 0:
            return True
    if shutil.which("xdotool"):
        if subprocess.run(
            ["xdotool", "type", "--clearmodifiers", "--delay", "1", "--", text],
            capture_output=True,
        ).returncode == 0:
            return True
    if not _wayland():
        try:
            from pynput.keyboard import Controller

            Controller().type(text)
            return True
        except Exception:
            pass
    return False


def _insert_direct(text: str) -> str | None:
    copied = False
    try:
        copied = _copy_and_wait(text)
    except Exception:
        log.debug("Буфер недоступен для прямой вставки", exc_info=True)

    if copied and _paste():
        return "direct"
    if _type(text):
        return "direct"
    return "copied" if copied else None


def _copy_and_wait(text: str, timeout: float = 1.5) -> bool:
    """Копирует во все доступные буферы и ждёт подтверждения каждого.

    Если подтвердить не удалось — Ctrl+V не нажимаем, иначе вставится
    предыдущее содержимое (та самая «2442»).
    """
    copied = []
    for backend in _backends():
        try:
            _copy_with(backend, text)
            copied.append(backend)
        except Exception:
            log.debug("Не удалось записать буфер %s", backend, exc_info=True)
    if not copied:
        return False

    pending = set(copied)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for backend in list(pending):
            try:
                if _read_with(backend) == text:
                    pending.discard(backend)
            except Exception:
                pass
        if not pending:
            return True
        time.sleep(0.05)
    log.warning("Буфер не подтвердил новый текст (%s) — вставка отменена", ", ".join(sorted(pending)))
    return False


def insert_text(text: str, mode: str = "paste", restore_clipboard: bool = False) -> bool:
    text = (text or "").strip()
    if not text:
        return False

    result = _insert_direct(text)
    if result == "direct":
        return True
    if result == "copied":
        _notify("Текст скопирован в буфер обмена — нажмите Ctrl+V")
        return True

    try:
        if _copy_and_wait(text):
            _notify("Текст скопирован в буфер обмена — нажмите Ctrl+V")
            return True
    except Exception:
        log.debug("Не удалось скопировать текст", exc_info=True)

    _notify(text[:250])
    return False


def foreground_title() -> str:
    if shutil.which("xdotool"):
        try:
            res = subprocess.run(
                ["xdotool", "getactivewindow", "getwindowname"],
                capture_output=True,
                text=True,
                timeout=0.5,
            )
            return res.stdout.strip()
        except Exception:
            pass
    return ""
