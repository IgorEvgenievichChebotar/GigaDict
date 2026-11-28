"""Интеграционный тест конвейера без реального микрофона."""
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gigaam_dictate import insert
from gigaam_dictate.app import DictateApp
from gigaam_dictate.config import load_config, setup_logging
from gigaam_dictate.audio import _resample

base = Path(__file__).resolve().parent
setup_logging(base)
cfg = load_config(base)
cfg["beep"] = False

app = DictateApp(base, cfg)
app.icon = None

t0 = time.perf_counter()
app.engine.load()
print(f"load: {time.perf_counter()-t0:.1f}s")

audio, sr = sf.read(base / "samples" / "sample_ru.wav", dtype="float32")
audio = _resample(audio, sr)


class FakeRecorder:
    device_label = "fake"

    def start(self):
        pass

    def stop(self):
        return audio

    def cancel(self):
        pass

    @property
    def active(self):
        return False


app.recorder = FakeRecorder()
captured = {}
insert.insert_text = lambda text, **kw: captured.setdefault("text", text) or True

app.state = "idle"
t0 = time.perf_counter()
app.begin()
time.sleep(0.3)
app.finish()
while app.state != "idle":
    time.sleep(0.01)
dt = time.perf_counter() - t0
print(f"end-to-end (без model load): {dt:.2f}s")
print("TEXT:", captured.get("text"))
print("MATCH:", "проверка распознавания речи" in captured.get("text", "").lower())

