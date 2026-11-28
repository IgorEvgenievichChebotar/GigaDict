"""Mel-спектрограмма GigaAM-v4 на numpy (без torchaudio)."""
from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16_000
N_FFT = 320
HOP = 160
N_MELS = 64
F_MIN = 0.0
F_MAX = 8000.0


def _hz_to_mel(freq):
    return 2595.0 * np.log10(1.0 + np.asarray(freq) / 700.0)


def _mel_to_hz(mels):
    return 700.0 * (10.0 ** (np.asarray(mels) / 2595.0) - 1.0)


def _filterbank() -> np.ndarray:
    all_freqs = np.linspace(0, SAMPLE_RATE // 2, N_FFT // 2 + 1)
    m_pts = np.linspace(_hz_to_mel(F_MIN), _hz_to_mel(F_MAX), N_MELS + 2)
    f_pts = _mel_to_hz(m_pts)
    f_diff = np.diff(f_pts)
    slopes = f_pts[None, :] - all_freqs[:, None]
    down = -slopes[:, :-2] / f_diff[:-1]
    up = slopes[:, 2:] / f_diff[1:]
    return np.maximum(0.0, np.minimum(down, up)).astype(np.float32)


_FB = _filterbank()
_WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)).astype(np.float32)


def log_mel(audio: np.ndarray) -> np.ndarray:
    """(N,) float32 16 kHz → (1, 64, T) float32, как torchaudio MelSpectrogram."""
    x = np.asarray(audio, dtype=np.float32).reshape(-1)
    if x.size < N_FFT:
        x = np.pad(x, (0, N_FFT - x.size))
    frames = np.lib.stride_tricks.sliding_window_view(x, N_FFT)[::HOP] * _WINDOW
    spec = np.fft.rfft(frames, n=N_FFT, axis=1)
    power = (spec.real**2 + spec.imag**2).T.astype(np.float32)
    mel = power.T @ _FB
    return np.log(np.clip(mel.T, 1e-9, 1e9)).astype(np.float32)[None, :, :]
