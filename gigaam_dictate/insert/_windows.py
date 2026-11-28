"""Windows: SendInput (Unicode/Ctrl+V) + pyperclip."""
from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes

from ._common import run_insert

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_CONTROL = 0x11
VK_RETURN = 0x0D
VK_TAB = 0x09
VK_V = 0x56

ULONG_PTR = wintypes.WPARAM


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def _send(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError(ctypes.get_last_error(), "SendInput не сработал")


def _key(vk: int, up: bool = False) -> INPUT:
    flags = KEYEVENTF_KEYUP if up else 0
    scan = user32.MapVirtualKeyW(vk, 0)
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk, scan, flags, 0, 0))


def _unicode_unit(unit: int, up: bool = False) -> INPUT:
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(0, unit, flags, 0, 0))


def send_ctrl_v(delay: float = 0.01) -> None:
    _send([_key(VK_CONTROL)])
    time.sleep(delay)
    _send([_key(VK_V)])
    time.sleep(delay)
    _send([_key(VK_V, True)])
    time.sleep(delay)
    _send([_key(VK_CONTROL, True)])


def send_unicode_text(text: str) -> None:
    for ch in text:
        if ch == "\n":
            _send([_key(VK_RETURN), _key(VK_RETURN, True)])
        elif ch == "\t":
            _send([_key(VK_TAB), _key(VK_TAB, True)])
        else:
            data = ch.encode("utf-16-le")
            units = [int.from_bytes(data[i : i + 2], "little") for i in range(0, len(data), 2)]
            seq = []
            for u in units:
                seq.extend([_unicode_unit(u), _unicode_unit(u, True)])
            _send(seq)
        time.sleep(0.002)


def _copy(text: str) -> None:
    import pyperclip

    for _ in range(4):
        try:
            pyperclip.copy(text)
            return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("Буфер обмена занят")


def _read() -> str:
    import pyperclip

    return pyperclip.paste()


def insert_text(text: str, mode: str = "paste", restore_clipboard: bool = False) -> bool:
    return run_insert(text, mode, restore_clipboard, _copy, _read, send_ctrl_v, send_unicode_text)


def foreground_title() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value
