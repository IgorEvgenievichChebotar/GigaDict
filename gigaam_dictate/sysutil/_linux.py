"""Linux: файловая блокировка, .desktop-автозапуск, zenity."""
from __future__ import annotations

import fcntl
import logging
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

_lock_file = None


def single_instance(name: str):
    global _lock_file
    path = Path(tempfile.gettempdir()) / f"{name.lower()}-{os.getuid()}.lock"
    handle = open(path, "a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    _lock_file = handle
    return handle


def message_box(text: str, title: str = "GigaDict", error: bool = False) -> None:
    kind = "--error" if error else "--info"
    for cmd in (
        ["zenity", kind, "--title", title, "--text", text],
        ["kdialog", "--title", title, "--error" if error else "--msgbox", text],
    ):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, check=False)
                return
            except Exception:
                pass
    if shutil.which("notify-send"):
        try:
            subprocess.run(["notify-send", "-a", title, title, text], check=False, timeout=5)
            return
        except Exception:
            pass
    log.info("%s: %s", title, text)


def open_path(path) -> None:
    if shutil.which("xdg-open"):
        try:
            subprocess.Popen(["xdg-open", str(path)])
            return
        except Exception:
            pass
    log.info("Открыть: %s", path)


def package_version(package: str = "gigadict") -> str | None:
    """Версия установленного .deb (None — пакет не установлен)."""
    if not shutil.which("dpkg-query"):
        return None
    try:
        res = subprocess.run(
            ["dpkg-query", "-W", "-f=${Version}", package],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except Exception:
        return None
    version = res.stdout.strip()
    if res.returncode == 0 and version:
        return version
    return None


def ask_yes_no(text: str, title: str = "GigaDict") -> bool | None:
    """Диалог Да/Нет. None — графических инструментов нет."""
    for cmd in (
        [
            "zenity", "--question", "--title", title, "--text", text,
            "--ok-label", "Обновить", "--cancel-label", "Позже",
        ],
        [
            "kdialog", "--title", title, "--yesno", text,
            "--yes-label", "Обновить", "--no-label", "Позже",
        ],
    ):
        if shutil.which(cmd[0]):
            try:
                return subprocess.run(cmd, check=False).returncode == 0
            except Exception:
                pass
    return None


def install_deb(path) -> tuple[bool, str]:
    """Устанавливает .deb через pkexec (пароль администратора)."""
    pkexec = shutil.which("pkexec")
    apt = shutil.which("apt-get")
    if not pkexec or not apt:
        return False, "Не найдены pkexec или apt-get."
    script = (
        "DEBIAN_FRONTEND=noninteractive "
        f"{shlex.quote(apt)} install -y {shlex.quote(str(path))}"
    )
    try:
        res = subprocess.run(
            [pkexec, "sh", "-c", script],
            capture_output=True,
            text=True,
            timeout=900,
        )
    except Exception as ex:
        return False, str(ex)
    if res.returncode == 0:
        return True, ""
    out = (res.stderr or res.stdout or "").strip()
    if res.returncode == 126:
        out = out or "Установка отменена."
    elif res.returncode == 127:
        out = out or "Нет прав на установку."
    return False, out[-800:]



def enable_dpi_awareness() -> None:
    return


def _autostart_file() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return config / "autostart" / "gigadict.desktop"


def autostart_enabled() -> bool:
    return _autostart_file().exists()


def set_autostart(enabled: bool, command: list[str]) -> bool:
    path = _autostart_file()
    if not enabled:
        try:
            path.unlink(missing_ok=True)
            return True
        except Exception:
            log.warning("Не удалось удалить автозапуск", exc_info=True)
            return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        exec_line = " ".join(shlex.quote(a) for a in command)
        path.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=GigaDict\n"
            "Comment=Голосовой ввод GigaAM\n"
            f"Exec={exec_line}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
        return True
    except Exception:
        log.warning("Не удалось включить автозапуск", exc_info=True)
        return False


def python_gui_executable() -> str:
    return os.sys.executable
