"""Чтение клавиатуры через /dev/input (Linux, включая Wayland).

Без внешних зависимостей: ioctl EVIOCGBIT для поиска клавиатур и разбор
struct input_event. Требуется доступ на чтение к /dev/input/event* —
его выдаёт udev-правило с TAG+="uaccess" (ставится вместе с .deb).
"""
from __future__ import annotations

import fcntl
import glob
import logging
import os
import select
import struct
import threading
import time

log = logging.getLogger(__name__)

EV_KEY = 0x01
KEY_A = 30
KEY_LEFTCTRL = 29
KEY_RIGHTCTRL = 97
KEY_MAX = 0x2FF
EVENT_FORMAT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)

# Устройства, которые создаём не мы: их события не должны считаться
# нажатиями физической клавиатуры.
SKIP_NAMES = ("gigadict virtual keyboard", "ydotoold virtual device")

CODES = {
    "ctrl_r": 97,
    "ctrl_l": 29,
    "alt_r": 100,
    "alt_l": 56,
    "shift_r": 54,
    "shift_l": 42,
    "f8": 66,
    "f9": 67,
    "f10": 68,
    "f11": 87,
    "f12": 88,
    "scroll_lock": 70,
    "pause": 119,
    "insert": 110,
    "home": 102,
    "end": 107,
    "page_up": 104,
    "page_down": 109,
    "space": 57,
    "tab": 15,
    "caps_lock": 58,
    "menu": 139,
    "compose": 127,
}
NAMES = {code: name for name, code in CODES.items()}

_available = None


def _ioc_read(nr: int, size: int) -> int:
    # _IOC(_IOC_READ, 'E', nr, size)
    return (2 << 30) | (size << 16) | (ord("E") << 8) | nr


def _eviocgbit(ev: int, size: int) -> int:
    return _ioc_read(0x20 + ev, size)


def _key_bitmap(fd: int):
    keys = bytearray((KEY_MAX + 7) // 8)
    try:
        fcntl.ioctl(fd, _eviocgbit(EV_KEY, len(keys)), keys)
    except OSError:
        return None
    return keys


def _has(keys: bytearray, code: int) -> bool:
    return bool(keys[code // 8] & (1 << (code % 8)))


def _is_keyboard(fd: int) -> bool:
    types = bytearray(8)
    try:
        fcntl.ioctl(fd, _eviocgbit(0, len(types)), types)
    except OSError:
        return False
    if not (types[0] & (1 << EV_KEY)):
        return False
    keys = _key_bitmap(fd)
    if keys is None:
        return False
    # Не требуем именно Right Ctrl: на некоторых клавиатурах её нет,
    # а на других она переназначена. Достаточно «это клавиатура».
    return _has(keys, KEY_A) and (
        _has(keys, KEY_LEFTCTRL) or _has(keys, KEY_RIGHTCTRL)
    )


def _device_name(fd: int) -> str:
    buf = bytearray(256)
    try:
        fcntl.ioctl(fd, _ioc_read(0x06, len(buf)), buf)
        return bytes(buf).split(b"\x00")[0].decode("utf-8", "replace")
    except OSError:
        return ""


def parse(spec: str) -> int:
    spec = (spec or "").strip().lower()
    if spec in CODES:
        return CODES[spec]
    if spec.startswith("ev") and spec[2:].isdigit():
        return int(spec[2:])
    raise ValueError(f"Неизвестная клавиша: {spec!r}")


def to_spec(code: int) -> str:
    return NAMES.get(code, f"ev{code}")


def available() -> bool:
    global _available
    if _available:
        return True
    for path in sorted(glob.glob("/dev/input/event*")):
        try:
            fd = os.open(path, os.O_RDONLY)
        except OSError:
            continue
        try:
            if _is_keyboard(fd) and not any(
                skip in _device_name(fd).lower() for skip in SKIP_NAMES
            ):
                _available = True
                return True
        finally:
            os.close(fd)
    # Отрицательный результат не кешируем: udev ACL может примениться
    # через секунду после входа в систему (автозапуск).
    return False


class EvdevListener:
    """Слушает клавиатуры; интерфейс совместим с pynput.Listener (.start/.stop)."""

    def __init__(self, spec: str, on_press, on_release, capture=None):
        self.code = parse(spec)
        self.on_press = on_press
        self.on_release = on_release
        self.capture = capture
        self._fds: list[int] = []
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()
        self._dedupe_lock = threading.Lock()
        self._last_event: dict[tuple[int, int], float] = {}
        self._logged_press = False
        self.fallback_note = None

    def start(self) -> None:
        caps = None
        names: list[str] = []
        for path in sorted(glob.glob("/dev/input/event*")):
            try:
                fd = os.open(path, os.O_RDONLY)
            except OSError:
                continue
            if not _is_keyboard(fd):
                os.close(fd)
                continue
            name = _device_name(fd)
            if any(skip in name.lower() for skip in SKIP_NAMES):
                os.close(fd)
                continue
            keys = _key_bitmap(fd)
            if keys is not None:
                caps = keys if caps is None else bytearray(
                    a | b for a, b in zip(caps, keys)
                )
            names.append(name or path)
            self._fds.append(fd)
            thread = threading.Thread(target=self._loop, args=(fd,), daemon=True)
            thread.start()
            self._threads.append(thread)
        if not self._fds:
            raise RuntimeError("Нет доступных клавиатур /dev/input")
        if caps is not None and self.code == KEY_RIGHTCTRL and not _has(caps, KEY_RIGHTCTRL):
            if _has(caps, KEY_LEFTCTRL):
                log.warning(
                    "Клавиатура не сообщает Right Ctrl — использую Left Ctrl"
                )
                self.code = KEY_LEFTCTRL
                self.fallback_note = (
                    "Клавиатура не сообщает Right Ctrl — используется Left Ctrl"
                )
            else:
                log.warning("На клавиатуре нет ни Right Ctrl, ни Left Ctrl")
        log.info("evdev: клавиатуры: %s", ", ".join(dict.fromkeys(names)))

    def _should_skip(self, code: int, value: int) -> bool:
        """Одинаковое событие от двух узлов одной клавиатуры — один раз."""
        now = time.monotonic()
        sig = (code, value)
        with self._dedupe_lock:
            last = self._last_event.get(sig)
            if last is not None and now - last < 0.05:
                return True
            self._last_event[sig] = now
            return False

    def _loop(self, fd: int) -> None:
        buffer = b""
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([fd], [], [], 0.5)
            except (OSError, ValueError):
                break
            if not ready:
                continue
            try:
                chunk = os.read(fd, EVENT_SIZE * 64)
            except OSError:
                break
            if not chunk:
                break
            buffer += chunk
            while len(buffer) >= EVENT_SIZE:
                _, _, etype, code, value = struct.unpack_from(EVENT_FORMAT, buffer, 0)
                buffer = buffer[EVENT_SIZE:]
                if etype != EV_KEY or value == 2:
                    continue
                if self._should_skip(code, value):
                    continue
                try:
                    if self.capture is not None and self.capture(code):
                        continue
                    if code == self.code:
                        if value == 1:
                            if not self._logged_press:
                                self._logged_press = True
                                log.info(
                                    "evdev: клавиша %s нажата (код %d)",
                                    NAMES.get(code, code),
                                    code,
                                )
                            self.on_press()
                        elif value == 0:
                            self.on_release()
                except Exception:
                    log.exception("Ошибка обработки клавиши evdev")

    def stop(self) -> None:
        self._stop.set()
        for fd in self._fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self._fds = []
