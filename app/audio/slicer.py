# -*- coding: utf-8 -*-
"""静音切片：移植 GPT-SoVITS tools/slicer2.py，修掉"短音频返回裸 waveform"的分支。

与原实现的差异（都是必须的）：
1. 短音频（短于 min_length）统一返回 [(waveform, 0, len)]，调用方永远拿到三元组；
2. 判定短音频用真实时长，不再用"samples 数 <= frames 数"这种跨单位比较；
3. 只保留字幕链路需要的参数（阈值/最短段/最短间隔/hop/保留静音）。
"""
from __future__ import annotations

import numpy as np


def get_rms(y: np.ndarray, frame_length: int = 2048, hop_length: int = 512) -> np.ndarray:
    """逐帧 RMS（取自 librosa 的实现，与 slicer2 完全一致）。"""
    padding = (int(frame_length // 2), int(frame_length // 2))
    y = np.pad(y, padding, mode="constant")
    axis = -1
    out_strides = y.strides + tuple([y.strides[axis]])
    x_shape_trimmed = list(y.shape)
    x_shape_trimmed[axis] -= frame_length - 1
    out_shape = tuple(x_shape_trimmed) + tuple([frame_length])
    xw = np.lib.stride_tricks.as_strided(y, shape=out_shape, strides=out_strides)
    target_axis = axis - 1 if axis < 0 else axis + 1
    xw = np.moveaxis(xw, -1, target_axis)
    slices = [slice(None)] * xw.ndim
    slices[axis] = slice(0, None, hop_length)
    x = xw[tuple(slices)]
    power = np.mean(np.abs(x) ** 2, axis=-2, keepdims=True)
    return np.sqrt(power)


class Slicer:
    def __init__(
        self,
        sr: int,
        threshold_db: float = -28.0,
        min_length_ms: int = 2000,
        min_interval_ms: int = 300,
        hop_size_ms: int = 10,
        max_sil_kept_ms: int = 500,
    ):
        if not min_length_ms >= min_interval_ms >= hop_size_ms:
            raise ValueError("参数需满足 min_length >= min_interval >= hop_size")
        if max_sil_kept_ms < hop_size_ms:
            raise ValueError("参数需满足 max_sil_kept >= hop_size")
        self.sr = sr
        self.threshold = 10 ** (threshold_db / 20.0)
        self.hop_size = round(sr * hop_size_ms / 1000)
        self.win_size = min(round(sr * min_interval_ms / 1000), 4 * self.hop_size)
        self.min_length_samples = round(sr * min_length_ms / 1000)
        self.min_length_frames = max(1, round(self.min_length_samples / self.hop_size))
        self.min_interval_frames = max(1, round(round(sr * min_interval_ms / 1000) / self.hop_size))
        self.max_sil_kept_frames = max(1, round(round(sr * max_sil_kept_ms / 1000) / self.hop_size))

    # -- 内部：按帧区间取音频 --
    def _apply(self, waveform: np.ndarray, begin: int, end: int) -> np.ndarray:
        if waveform.ndim > 1:
            return waveform[:, begin * self.hop_size: min(waveform.shape[1], end * self.hop_size)]
        return waveform[begin * self.hop_size: min(waveform.shape[0], end * self.hop_size)]

    def slice(self, waveform: np.ndarray) -> list[tuple[np.ndarray, int, int]]:
        """返回 [(chunk, start_sample, end_sample)]，start/end 是采样点下标（按 self.sr）。"""
        if waveform.ndim > 1:
            samples = waveform.mean(axis=0)
        else:
            samples = waveform
        total_samples = int(samples.shape[0])
        if total_samples <= self.min_length_samples:
            return [(waveform, 0, total_samples)]

        rms_list = get_rms(
            y=samples, frame_length=self.win_size, hop_length=self.hop_size
        ).squeeze(0)
        sil_tags: list[tuple[int, int]] = []
        silence_start: int | None = None
        clip_start = 0

        for i, rms in enumerate(rms_list):
            if rms < self.threshold:
                if silence_start is None:
                    silence_start = i
                continue
            if silence_start is None:
                continue
            is_leading_silence = silence_start == 0 and i > self.max_sil_kept_frames
            need_slice_middle = (
                i - silence_start >= self.min_interval_frames
                and i - clip_start >= self.min_length_frames
            )
            if not is_leading_silence and not need_slice_middle:
                silence_start = None
                continue
            if i - silence_start <= self.max_sil_kept_frames:
                pos = int(rms_list[silence_start: i + 1].argmin()) + silence_start
                if silence_start == 0:
                    sil_tags.append((0, pos))
                else:
                    sil_tags.append((pos, pos))
                clip_start = pos
            elif i - silence_start <= self.max_sil_kept_frames * 2:
                pos = int(rms_list[i - self.max_sil_kept_frames: silence_start + self.max_sil_kept_frames + 1].argmin())
                pos += i - self.max_sil_kept_frames
                pos_l = int(rms_list[silence_start: silence_start + self.max_sil_kept_frames + 1].argmin()) + silence_start
                pos_r = int(rms_list[i - self.max_sil_kept_frames: i + 1].argmin()) + i - self.max_sil_kept_frames
                if silence_start == 0:
                    sil_tags.append((0, pos_r))
                    clip_start = pos_r
                else:
                    sil_tags.append((min(pos_l, pos), max(pos_r, pos)))
                    clip_start = max(pos_r, pos)
            else:
                pos_l = int(rms_list[silence_start: silence_start + self.max_sil_kept_frames + 1].argmin()) + silence_start
                pos_r = int(rms_list[i - self.max_sil_kept_frames: i + 1].argmin()) + i - self.max_sil_kept_frames
                if silence_start == 0:
                    sil_tags.append((0, pos_r))
                else:
                    sil_tags.append((pos_l, pos_r))
                clip_start = pos_r
            silence_start = None

        total_frames = rms_list.shape[0]
        if silence_start is not None and total_frames - silence_start >= self.min_interval_frames:
            silence_end = min(total_frames, silence_start + self.max_sil_kept_frames)
            pos = int(rms_list[silence_start: silence_end + 1].argmin()) + silence_start
            sil_tags.append((pos, total_frames + 1))

        chunks: list[tuple[np.ndarray, int, int]] = []
        if not sil_tags:
            chunks.append((waveform, 0, int(total_frames * self.hop_size)))
            return chunks

        if sil_tags[0][0] > 0:
            chunks.append((
                self._apply(waveform, 0, sil_tags[0][0]),
                0,
                int(sil_tags[0][0] * self.hop_size),
            ))
        for i in range(len(sil_tags) - 1):
            begin, end = sil_tags[i][1], sil_tags[i + 1][0]
            chunks.append((
                self._apply(waveform, begin, end),
                int(begin * self.hop_size),
                int(end * self.hop_size),
            ))
        if sil_tags[-1][1] < total_frames:
            begin = sil_tags[-1][1]
            chunks.append((
                self._apply(waveform, begin, total_frames),
                int(begin * self.hop_size),
                int(total_frames * self.hop_size),
            ))
        return [(c, s, e) for c, s, e in chunks if e > s and len(c) > 0]
