# -*- coding: utf-8 -*-
"""音频解码：统一用 ffmpeg 解成 16 kHz 单声道 float32，不依赖 soundfile 的格式支持。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np


class AudioDecodeError(RuntimeError):
    pass


def decode(path: str | Path, sample_rate: int = 16000, ffmpeg: str = "ffmpeg") -> np.ndarray:
    """把任意音频解码成 float32 单声道 [-1, 1]。整段载入内存（2 小时约 460 MB）。"""
    src = str(path)
    if not Path(src).exists():
        raise AudioDecodeError(f"音频文件不存在: {src}")
    cmd = [
        ffmpeg, "-v", "error", "-nostdin", "-i", src,
        "-f", "s16le", "-ac", "1", "-ar", str(sample_rate), "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()[-500:]
        raise AudioDecodeError(f"ffmpeg 解码失败: {err or '未知错误'}")
    audio = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    if audio.size == 0:
        raise AudioDecodeError("解码结果为空（可能没有音轨）")
    return audio


def duration_seconds(audio: np.ndarray, sample_rate: int = 16000) -> float:
    return round(len(audio) / float(sample_rate), 3)
