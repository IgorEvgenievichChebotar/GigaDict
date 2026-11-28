"""Сгенерировать assets/icon.png, icon.ico, icon.icns."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "assets"
OUT.mkdir(exist_ok=True)
S = 256
BLUE = (58, 122, 196)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.ellipse((2, 2, S - 3, S - 3), fill=BLUE)
d.rounded_rectangle((104, 50, 152, 136), radius=24, fill="white")
d.arc((78, 86, 178, 178), start=0, end=180, fill="white", width=12)
d.line((128, 178, 128, 206), fill="white", width=12)
d.line((100, 206, 156, 206), fill="white", width=12)

img.save(OUT / "icon.png")
img.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

print("icons written")

