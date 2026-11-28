"""Вставка текста в активное окно (кроссплатформенная точка входа)."""
from __future__ import annotations

import sys

if sys.platform.startswith("win"):
    from ._windows import foreground_title, insert_text
else:
    from ._linux import foreground_title, insert_text

__all__ = ["insert_text", "foreground_title"]
