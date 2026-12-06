# -*- coding: utf-8 -*-
"""ASR 引擎：加载 paraformer + 标点模型，按总秒数分批识别。

调用形状来自已跑通的探针（.temp/local_asr_probe/verify_splitter.py）：
    asr.generate(input=[wav...], batch_size_s=120)
    punc.generate(input=[text...])
"""
from __future__ import annotations

import time
from pathlib import Path
from threading import Lock
from typing import Callable

import numpy as np
import soundfile as sf

from app.config import Config

ProgressFn = Callable[[int, int], None]


class AsrEngine:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._asr = None
        self._punc = None
        self._lock = Lock()
        self.load_seconds = 0.0

    @property
    def model_loaded(self) -> bool:
        return self._asr is not None

    # -- 模型生命周期 --
    def load(self) -> float:
        with self._lock:
            if self._asr is not None:
                return self.load_seconds
            from funasr import AutoModel

            asr_dir = str(self.cfg.path("model.asr", "models/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch"))
            punc_dir = str(self.cfg.path("model.punc", "models/punc_ct-transformer_zh-cn-common-vocab272727-pytorch"))
            t0 = time.time()
            self._asr = AutoModel(model=asr_dir, device=self.cfg.device, disable_update=True)
            self._punc = AutoModel(model=punc_dir, device=self.cfg.device, disable_update=True)
            self.load_seconds = round(time.time() - t0, 2)
            return self.load_seconds

    def unload(self) -> None:
        self._asr = None
        self._punc = None

    # -- 识别 --
    def transcribe(
        self,
        chunks: list[np.ndarray],
        sr: int,
        tmp_dir: Path,
        batch_seconds: float,
        progress: ProgressFn | None = None,
    ) -> list[str]:
        self.load()
        tmp_dir.mkdir(parents=True, exist_ok=True)
        paths: list[str] = []
        for i, chunk in enumerate(chunks):
            p = tmp_dir / f"{i:05d}.wav"
            sf.write(str(p), np.asarray(chunk, dtype=np.float32), sr)
            paths.append(str(p))

        texts = [""] * len(chunks)
        groups: list[list[int]] = []
        cur: list[int] = []
        cur_seconds = 0.0
        for i, chunk in enumerate(chunks):
            seconds = len(chunk) / float(sr)
            if cur and cur_seconds + seconds > batch_seconds:
                groups.append(cur)
                cur, cur_seconds = [], 0.0
            cur.append(i)
            cur_seconds += seconds
        if cur:
            groups.append(cur)

        done = 0
        for group in groups:
            # 组内按段长排序再送模型：短段与长段混送会按最长段 padding，排序能显著省算力。
            order = sorted(group, key=lambda i: len(chunks[i]))
            results = self._asr.generate(
                input=[paths[i] for i in order],
                batch_size_s=int(batch_seconds),
                batch_size=8,
            )
            for idx, item in zip(order, results):
                texts[idx] = str((item or {}).get("text", "") or "").strip()
            done += len(group)
            if progress:
                progress(done, len(chunks))
        return texts

    def retry_empty(
        self,
        chunks: list[np.ndarray],
        texts: list[str],
        sr: int,
        tmp_dir: Path,
    ) -> tuple[list[str], int]:
        """把连续的空段合并重试一次；仍为空则留空（由上层记 unrecognized gap）。"""
        n = len(chunks)
        i = 0
        recovered = 0
        while i < n:
            if texts[i]:
                i += 1
                continue
            j = i
            while j + 1 < n and not texts[j + 1]:
                j += 1
            merged = np.concatenate([chunks[k] for k in range(i, j + 1)])
            p = tmp_dir / f"retry_{i:05d}.wav"
            sf.write(str(p), np.asarray(merged, dtype=np.float32), sr)
            res = self._asr.generate(input=[str(p)])
            text = str((res[0] if res else {}).get("text", "") or "").strip()
            if text:
                texts[i] = text
                recovered += 1
            i = j + 1
        return texts, recovered

    # -- 标点 --
    def punctuate(self, texts: list[str]) -> list[str]:
        self.load()
        index = [i for i, t in enumerate(texts) if t]
        if not index:
            return texts
        results = self._punc.generate(input=[texts[i] for i in index])
        out = list(texts)
        for k, i in enumerate(index):
            if k < len(results):
                out[i] = str((results[k] or {}).get("text", "") or texts[i]).strip()
        return out
