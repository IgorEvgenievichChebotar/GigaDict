"""Платформенные мелочи: один экземпляр, автозапуск, сообщения, DPI."""
from __future__ import annotations

import sys

if sys.platform.startswith("win"):
    from ._windows import (
        autostart_enabled,
        enable_dpi_awareness,
        message_box,
        open_path,
        python_gui_executable,
        set_autostart,
        single_instance,
    )
else:
    from ._linux import (
        autostart_enabled,
        enable_dpi_awareness,
        message_box,
        open_path,
        python_gui_executable,
        set_autostart,
        single_instance,
    )

__all__ = [
    "autostart_enabled",
    "enable_dpi_awareness",
    "message_box",
    "open_path",
    "python_gui_executable",
    "set_autostart",
    "single_instance",
]
