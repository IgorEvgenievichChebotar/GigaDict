"""GigaAM-v4 INT8 (ONNX Runtime, CPU): загрузка и распознавание."""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

import numpy as np

from .features import log_mel

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
MAX_CHUNK = 24 * SAMPLE_RATE
CHUNK_OVERLAP = int(0.8 * SAMPLE_RATE)

ONNX_REPO = "guest363/gigaam-v4-e2e-rnnt-int8-onnx"
ONNX_FILES = ["rnnt_encoder.onnx", "rnnt_advance.onnx", "rnnt_e2e_tokenizer.model"]


def _trim_silence(audio: np.ndarray) -> np.ndarray:
    if audio.size == 0:
        return audio
    frame = 320
    n = audio.size // frame
    if n < 2:
        return audio
    frames = audio[: n * frame].reshape(n, frame)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    peak = float(rms.max())
    if peak < 1e-4:
        return audio
    thr = max(peak * 0.06, 0.0025)
    active = np.flatnonzero(rms > thr)
    if active.size == 0:
        return audio
    start = max(0, (active[0] - 5) * frame)
    end = min(audio.size, (active[-1] + 6) * frame)
    return audio[start:end]


def _join_texts(prev: str, nxt: str) -> str:
    if not prev:
        return nxt
    if not nxt:
        return prev
    pw, nw = prev.split(), nxt.split()
    norm = lambda w: w.lower().strip(".,!?;:—-\"'«»()")
    best = 0
    for k in range(min(12, len(pw), len(nw)), 0, -1):
        if [norm(w) for w in pw[-k:]] == [norm(w) for w in nw[:k]]:
            best = k
            break
    return prev + " " + " ".join(nw[best:])


class AsrEngine:
    """Единственный режим: INT8 ONNX на CPU. GPU и VRAM не используются."""

    def __init__(self) -> None:
        self._enc = None
        self._adv = None
        self._sp = None
        self._enc_names: list[str] = []
        self._adv_names: list[str] = []
        self._lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self._enc is not None

    @property
    def backend(self) -> str:
        return "INT8 · ONNX · CPU"

    @property
    def device_name(self) -> str:
        return "CPU"

    def load(self) -> None:
        with self._lock:
            if self.ready:
                return
            self._load()

    def _load(self) -> None:
        from . import config as cfgmod

        bundled = cfgmod.resource_dir() / "model"
        if (bundled / "rnnt_encoder.onnx").exists():
            log.info("Использую встроенную модель: %s", bundled)
            path = bundled
        else:
            from huggingface_hub import snapshot_download

            log.info("Загрузка ONNX INT8 модели %s ...", ONNX_REPO)
            try:
                path = Path(snapshot_download(ONNX_REPO, allow_patterns=ONNX_FILES, local_files_only=True))
            except Exception:
                log.info("ONNX-модель не найдена в кэше — скачиваю (~240 МБ)")
                path = Path(snapshot_download(ONNX_REPO, allow_patterns=ONNX_FILES))

        import onnxruntime as ort
        import sentencepiece as spm

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        opts.intra_op_num_threads = min(8, os.cpu_count() or 4)

        self._enc = ort.InferenceSession(
            str(path / "rnnt_encoder.onnx"),
            providers=["CPUExecutionProvider"],
            sess_options=opts,
        )
        self._adv = ort.InferenceSession(
            str(path / "rnnt_advance.onnx"),
            providers=["CPUExecutionProvider"],
            sess_options=opts,
        )
        self._sp = spm.SentencePieceProcessor(model_file=str(path / "rnnt_e2e_tokenizer.model"))
        self._enc_names = [i.name for i in self._enc.get_inputs()]
        self._adv_names = [i.name for i in self._adv.get_inputs()]

        self._infer(np.zeros(SAMPLE_RATE, dtype=np.float32))
        log.info("ONNX INT8 модель готова (%s)", path)

    def _infer(self, audio: np.ndarray) -> str:
        feats = log_mel(audio)
        length = np.array([feats.shape[-1]], dtype=np.int64)
        elen, head = self._enc.run(
            None, {self._enc_names[0]: feats, self._enc_names[1]: length}
        )
        (tokens,) = self._adv.run(
            None, {self._adv_names[0]: head, self._adv_names[1]: elen}
        )
        return self._sp.decode([int(x) for x in tokens[:, 0, 0] if x >= 0]).strip()

    def transcribe(self, audio: np.ndarray) -> str:
        if not self.ready:
            raise RuntimeError("Модель ещё не загружена")
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        audio = _trim_silence(audio)
        if audio.size < int(0.3 * SAMPLE_RATE):
            return ""
        if float(np.max(np.abs(audio))) < 0.0015:
            return ""

        with self._lock:
            if audio.size <= 30 * SAMPLE_RATE:
                return self._infer(audio)

            text = ""
            pos = 0
            while pos < audio.size:
                seg = audio[pos : pos + MAX_CHUNK + CHUNK_OVERLAP]
                text = _join_texts(text, self._infer(seg))
                pos += MAX_CHUNK
                log.debug("Кусок до %.1f c распознан", pos / SAMPLE_RATE)
            return text
