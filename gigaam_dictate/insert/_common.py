"""Общий сценарий вставки: буфер + Ctrl/Cmd+V или посимвольный набор."""
from __future__ import annotations

import logging
import time

log = logging.getLogger(__name__)


def run_insert(text, mode, restore_clipboard, copy_fn, read_fn, paste_fn, type_fn) -> bool:
    text = (text or "").strip()
    if not text:
        return False

    if mode == "type":
        type_fn(text)
        return True

    previous = None
    try:
        previous = read_fn()
    except Exception:
        pass

    try:
        copy_fn(text)
        time.sleep(0.05)
        paste_fn()
    except Exception:
        log.warning("Буфер обмена недоступен — печатаю символы", exc_info=True)
        type_fn(text)
        return True

    if restore_clipboard and previous is not None:
        time.sleep(0.4)
        try:
            copy_fn(previous)
        except Exception:
            pass
    return True
