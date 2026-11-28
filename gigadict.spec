# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller: сборка GigaDict для Windows и Linux."""
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs, collect_submodules

datas, binaries, hiddenimports = [], [], []

for pkg in ("sentencepiece", "soundfile"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# onnxruntime: только инференс, без training-подмодулей (они тянут torch)
binaries += collect_dynamic_libs("onnxruntime")
hiddenimports += ["onnxruntime"]

hiddenimports += [
    "sounddevice",
    "soxr",
    "PIL",
    "pynput",
    "pyperclip",
    "huggingface_hub",
    "platformdirs",
    "numpy",
]
hiddenimports += collect_submodules("pynput")

if os.path.isdir("model"):
    datas.append(("model", "model"))

excludes_linux = []

if sys.platform.startswith("win"):
    hiddenimports += collect_submodules("pystray")
    hiddenimports += ["pystray._win32", "pynput.keyboard._win32", "pynput.mouse._win32"]
    icon = "assets/icon.ico"
else:
    hiddenimports += ["dbus_next", "dbus_next.aio", "dbus_next.service"]
    hiddenimports += ["pynput.keyboard._xorg", "pynput.mouse._xorg"]
    icon = None
    excludes_linux = ["pystray", "tkinter"]

a = Analysis(
    ["app_main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "IPython",
        "pytest",
        "notebook",
        "tensorflow",
        "torch",
        "torchaudio",
        "transformers",
        "onnx",
        "tokenizers",
        "safetensors",
        "hydra",
        "omegaconf",
    ] + excludes_linux,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GigaDict",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=icon,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="GigaDict",
)









