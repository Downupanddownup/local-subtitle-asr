# -*- coding: utf-8 -*-
"""单段限长：超过 max_seconds 的段强制再切，切点取窗口内能量最低处。

只有切点确实落在静音里，才补 overlap_ms 的重叠；否则不加重叠，
避免同一句话被识别两遍（重复比丢字更难发现）。
"""
from __future__ import annotations

import numpy as np

from app.audio.slicer import get_rms

_WIN = 400   # 25 ms
_HOP = 160   # 10 ms


def _frame_rms(x: np.ndarray) -> np.ndarray:
    if len(x) < _WIN:
        return np.array([float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0])
    return get_rms(y=x, frame_length=_WIN, hop_length=_HOP).squeeze(0)


def _find_cut(seg: np.ndarray, max_seconds: float, sr: int) -> int:
    """在 [0.35*max, 0.95*max] 内找能量最低的采样点。"""
    total = len(seg)
    lo = int(total * 0.0 + max_seconds * 0.35 * sr)
    hi = min(total - 1, int(max_seconds * 0.95 * sr))
    lo = max(_WIN, min(lo, hi - 1))
    rms = _frame_rms(seg)
    f_lo = min(max(1, lo // _HOP), len(rms) - 1)
    f_hi = min(max(f_lo + 1, hi // _HOP), len(rms))
    if f_hi <= f_lo:
        return max(1, int(max_seconds * sr))
    idx = f_lo + int(np.argmin(rms[f_lo:f_hi]))
    return int(idx * _HOP)


def _silent_at(seg: np.ndarray, pos: int, threshold_amp: float) -> bool:
    rms = _frame_rms(seg)
    idx = min(max(0, pos // _HOP), len(rms) - 1)
    return float(rms[idx]) < threshold_amp


def force_limit(
    segments: list[tuple[np.ndarray, int, int]],
    sr: int,
    max_seconds: float,
    overlap_ms: int,
    threshold_db: float,
) -> list[tuple[np.ndarray, int, int]]:
    threshold_amp = 10 ** (threshold_db / 20.0)
    max_len = int(max_seconds * sr)
    overlap = int(overlap_ms * sr / 1000)
    out: list[tuple[np.ndarray, int, int]] = []

    for chunk, start, end in segments:
        if len(chunk) <= max_len:
            out.append((chunk, start, end))
            continue
        offset = 0
        guard = 0
        while len(chunk) - offset > max_len and guard < 500:
            guard += 1
            seg = chunk[offset:]
            cut = _find_cut(seg, max_seconds, sr)
            cut = max(int(max_seconds * sr * 0.3), min(cut, len(seg) - int(0.3 * sr)))
            if cut <= 0:
                cut = max_len
            out.append((chunk[offset:offset + cut], start + offset, start + offset + cut))
            next_offset = offset + cut
            if overlap > 0 and _silent_at(seg, cut, threshold_amp):
                next_offset = max(offset + 1, offset + cut - overlap)
            offset = next_offset
        if offset < len(chunk):
            out.append((chunk[offset:], start + offset, start + len(chunk)))
    return [(c, s, e) for c, s, e in out if len(c) > 0 and e > s]
