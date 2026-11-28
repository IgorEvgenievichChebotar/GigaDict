"""Консольная проверка движка: python transcribe_file.py <audio>"""
import sys
import time
from pathlib import Path

import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gigaam_dictate.audio import _resample
from gigaam_dictate.engine import AsrEngine


def main():
    if len(sys.argv) < 2:
        print("usage: transcribe_file.py <audio-file>")
        return 1
    audio, sr = sf.read(sys.argv[1], dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    audio = _resample(audio, sr)
    eng = AsrEngine()
    t0 = time.perf_counter()
    eng.load()
    load = time.perf_counter() - t0
    t0 = time.perf_counter()
    text = eng.transcribe(audio)
    dt = time.perf_counter() - t0
    print(f"backend={eng.backend} load={load:.1f}s transcribe={dt:.3f}s audio={len(audio)/16000:.1f}s")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
