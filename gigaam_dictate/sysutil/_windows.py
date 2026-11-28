"""Windows: мьютекс, ярлык автозапуска, MessageBox, DPI."""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from ctypes import wintypes

log = logging.getLogger(__name__)

CREATE_NO_WINDOW = 0x08000000

_mutex_handle = None


def single_instance(name: str):
    """Мьютекс на сеанс. None, если приложение уже запущено."""
    global _mutex_handle
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    _mutex_handle = handle
    return handle


def message_box(text: str, title: str = "GigaDict", error: bool = False) -> None:
    try:
        flags = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
        ctypes.windll.user32.MessageBoxW(None, text, title, flags)
    except Exception:
        log.info("%s: %s", title, text)


def open_path(path) -> None:
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except Exception:
        log.info("Открыть: %s", path)


def enable_dpi_awareness() -> None:
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        log.debug("DPI-awareness недоступен")


def _startup_link() -> str:
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(
        appdata, r"Microsoft\Windows\Start Menu\Programs\Startup", "GigaDict.lnk"
    )


def autostart_enabled() -> bool:
    return os.path.exists(_startup_link())


def set_autostart(enabled: bool, command: list[str]) -> bool:
    link = _startup_link()
    if not enabled:
        try:
            if os.path.exists(link):
                os.remove(link)
            return True
        except Exception:
            log.warning("Не удалось удалить автозапуск", exc_info=True)
            return False

    target = command[0]
    args = " ".join(f'"{a}"' if " " in a else a for a in command[1:])
    os.makedirs(os.path.dirname(link), exist_ok=True)
    script = (
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{link}');"
        f"$s.TargetPath='{target}';"
        f"$s.Arguments='{args}';"
        f"$s.WorkingDirectory='{os.path.dirname(target) or os.getcwd()}';"
        "$s.Save()"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            log.warning("Автозапуск: %s", (res.stderr or "").strip())
            return False
        return os.path.exists(link)
    except Exception:
        log.warning("Не удалось включить автозапуск", exc_info=True)
        return False


def python_gui_executable() -> str:
    """pythonw.exe для запуска без консоли (только для режима исходников)."""
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        candidate = exe[:-10] + "pythonw.exe"
        if os.path.exists(candidate):
            return candidate
    return exe
