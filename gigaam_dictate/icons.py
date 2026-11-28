"""Иконки и подписи состояний."""
from __future__ import annotations

from PIL import Image, ImageDraw

COLORS = {
    "loading": (130, 130, 130),
    "idle": (58, 122, 196),
    "recording": (214, 64, 64),
    "processing": (222, 154, 32),
}

STATE_TEXT = {
    "loading": "загрузка модели…",
    "idle": "готов",
    "recording": "запись…",
    "processing": "распознаю…",
}


def make_icon(color) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((1, 1, 63, 63), fill=color)
    d.rounded_rectangle((26, 13, 38, 34), radius=6, fill="white")
    d.arc((20, 22, 44, 44), start=0, end=180, fill="white", width=3)
    d.line((32, 44, 32, 51), fill="white", width=3)
    d.line((25, 51, 39, 51), fill="white", width=3)
    return img
