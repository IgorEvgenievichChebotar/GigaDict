"""Инъекция Ctrl+V через /dev/uinput (Linux, включая Wayland).

Устройство создаётся один раз и переиспользуется: создание/удаление
виртуальной клавиатуры на каждую вставку вызывало мерцание фокуса.
"""
from __future__ import annotations

import fcntl
import logging
import os
import struct
import threading
import time

log = logging.getLogger(__name__)

EV_SYN = 0
EV_KEY = 1
KEY_LEFTCTRL = 29
KEY_V = 47

EVENT_FORMAT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)


def _io(nr: int) -> int:
    return (ord("U") << 8) | nr


def _iow(nr: int, size: int) -> int:
    return (1 << 30) | (size << 16) | (ord("U") << 8) | nr


UI_DEV_CREATE = _io(1)
UI_DEV_DESTROY = _io(2)
UI_DEV_SETUP = _iow(3, 92)
UI_SET_EVBIT = _iow(100, 4)
UI_SET_KEYBIT = _iow(101, 4)

_fd = None
_lock = threading.Lock()


def _open_device() -> int:
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        for key in (KEY_LEFTCTRL, KEY_V):
            fcntl.ioctl(fd, UI_SET_KEYBIT, key)

        name = b"GigaDict virtual keyboard"
        setup = struct.pack("HHHH80sI", 0x03, 0x1D6B, 0x0104, 1, name, 0)
        try:
            fcntl.ioctl(fd, UI_DEV_SETUP, setup)
        except OSError:
            os.write(fd, struct.pack("80sHHHHI", name, 0x03, 0x1D6B, 0x0104, 1, 0))
        fcntl.ioctl(fd, UI_DEV_CREATE)
        time.sleep(0.08)
        return fd
    except Exception:
        try:
            os.close(fd)
        except Exception:
            pass
        raise


def available() -> bool:
    try:
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return False
    os.close(fd)
    return True


def warmup() -> bool:
    """Создаёт виртуальную клавиатуру заранее, чтобы не мигать при вставке."""
    try:
        ensure_device()
        log.info("uinput: виртуальная клавиатура готова")
        return True
    except Exception:
        log.warning("uinput недоступен: %s", "нет доступа к /dev/uinput", exc_info=True)
        return False


def ensure_device() -> int:
    global _fd
    with _lock:
        if _fd is None:
            _fd = _open_device()
        return _fd


def _emit(fd: int, etype: int, code: int, value: int) -> None:
    os.write(fd, struct.pack(EVENT_FORMAT, 0, 0, etype, code, value))


def paste() -> bool:
    global _fd
    try:
        with _lock:
            if _fd is None:
                _fd = _open_device()
            fd = _fd
            try:
                _emit(fd, EV_KEY, KEY_LEFTCTRL, 1)
                _emit(fd, EV_KEY, KEY_V, 1)
                _emit(fd, EV_SYN, 0, 0)
                time.sleep(0.03)
                _emit(fd, EV_KEY, KEY_V, 0)
                _emit(fd, EV_KEY, KEY_LEFTCTRL, 0)
                _emit(fd, EV_SYN, 0, 0)
                time.sleep(0.05)
                return True
            except Exception:
                # Отпускаем клавиши, чтобы Ctrl не «залип», и пересоздадим
                # устройство при следующей попытке.
                try:
                    _emit(fd, EV_KEY, KEY_V, 0)
                    _emit(fd, EV_KEY, KEY_LEFTCTRL, 0)
                    _emit(fd, EV_SYN, 0, 0)
                except Exception:
                    pass
                try:
                    os.close(fd)
                except Exception:
                    pass
                _fd = None
                raise
    except Exception:
        log.debug("uinput: не удалось нажать Ctrl+V", exc_info=True)
        return False


def close() -> None:
    global _fd
    with _lock:
        fd = _fd
        _fd = None
    if fd is not None:
        try:
            fcntl.ioctl(fd, UI_DEV_DESTROY)
        except Exception:
            pass
        try:
            os.close(fd)
        except Exception:
            pass
