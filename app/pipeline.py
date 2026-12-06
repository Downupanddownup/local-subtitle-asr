# -*- coding: utf-8 -*-
"""唯一一条管线：解码 → 切片 → 限长 → 识别 → 标点 → 断行 → 空档 → 导出。

任何一步出问题，只有"音频读不出"会让流程失败；其余一律降级并记告警。
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any, Callable

from app.audio.limiter import force_limit
from app.audio.loader import decode
from app.audio.slicer import Slicer
from app.asr.engine import AsrEngine
from app.config import Config
from app.subtitle import lines as lines_mod
from app.subtitle import timeline, export

StageFn = Callable[[str, int, int], None]


def process(
    audio_path: str | Path,
    cfg: Config,
    progress: StageFn | None = None,
    job_id: str | None = None,
    engine: AsrEngine | None = None,
) -> dict[str, Any]:
    started = time.time()
    sr = cfg.sample_rate
    audio_path = Path(audio_path)

    def report(stage: str, done: int = 0, total: int = 0) -> None:
        if progress:
            progress(stage, done, total)

    # 1. 解码
    report("decode")
    decode_started = time.time()
    wave = decode(audio_path, sample_rate=sr, ffmpeg=str(cfg.get("audio.ffmpeg", "ffmpeg")))
    duration = round(len(wave) / float(sr), 3)
    decode_seconds = round(time.time() - decode_started, 2)

    # 2. 切片 + 3. 限长
    report("slice")
    slice_started = time.time()
    slicer = Slicer(
        sr=sr,
        threshold_db=float(cfg.get("slice.threshold_db", -28)),
        min_length_ms=int(cfg.get("slice.min_length_ms", 2000)),
        min_interval_ms=int(cfg.get("slice.min_interval_ms", 300)),
        hop_size_ms=int(cfg.get("slice.hop_size_ms", 10)),
        max_sil_kept_ms=int(cfg.get("slice.max_sil_kept_ms", 500)),
    )
    segments = slicer.slice(wave)
    segments = force_limit(
        segments,
        sr=sr,
        max_seconds=cfg.max_seconds,
        overlap_ms=int(cfg.get("segment.overlap_ms", 200)),
        threshold_db=float(cfg.get("slice.threshold_db", -28)),
    )
    slice_seconds = round(time.time() - slice_started, 2)

    # 4. 识别（含空段合并重试）
    report("asr", 0, len(segments))
    asr_started = time.time()
    engine = engine or AsrEngine(cfg)
    load_seconds = engine.load()
    tmp_dir = cfg.path("paths.data", "data") / "tmp" / (job_id or uuid.uuid4().hex)
    chunks = [seg[0] for seg in segments]
    texts = engine.transcribe(
        chunks, sr, tmp_dir,
        batch_seconds=cfg.batch_seconds,
        progress=(lambda done, total: report("asr", done, total)) if progress else None,
    )
    texts, recovered = engine.retry_empty(chunks, texts, sr, tmp_dir)
    asr_seconds = round(time.time() - asr_started, 2)

    # 5. 标点
    report("punct")
    punc_started = time.time()
    texts = engine.punctuate(texts)
    punc_seconds = round(time.time() - punc_started, 2)

    # 6. 断行
    report("lines")
    seg_tuples = [
        (round(start / sr, 3), round(end / sr, 3), text)
        for (_, start, end), text in zip(segments, texts)
    ]
    lines, degraded = lines_mod.build_lines(seg_tuples, cfg.max_chars)

    # 7. 空档与短空档合并
    report("timeline")
    gaps = timeline.build_gaps(
        seg_tuples, duration, float(cfg.get("gap.min_record_seconds", 1.5))
    )
    chained = timeline.close_short_gaps(
        lines,
        float(cfg.get("gap.close_below_seconds", 0.5)),
        float(cfg.get("gap.close_lead_seconds", 0.08)),
    )

    # 8. 统计与告警
    speech_seconds = round(sum(e - s for s, e, t in seg_tuples if (t or "").strip()), 3)
    chars = sum(len(str(line.get("text") or "")) for line in lines)
    coverage = round(speech_seconds / duration, 3) if duration else 0.0
    cps = round(chars / duration, 2) if duration else 0.0

    warnings: list[dict[str, str]] = []
    if chars == 0:
        warnings.append({"code": "no_speech_detected", "detail": "未识别到语音"})
    elif cps < 2.5:
        warnings.append({
            "code": "low_coverage",
            "detail": f"识别密度 {cps} 字/秒，低于 2.5 字/秒的参考值，可能漏识别",
        })
    if degraded:
        warnings.append({"code": "line_degraded", "detail": f"{degraded} 段降级为整行"})
    empty_segments = sum(1 for _, _, t in seg_tuples if not (t or "").strip())
    if empty_segments:
        warnings.append({"code": "segment_empty", "detail": f"{empty_segments} 段未识别到文本"})

    result: dict[str, Any] = {
        "job_id": job_id or "",
        "source": "local_asr",
        "audio": {
            "duration_seconds": duration,
            "language": "zh-CN",
            "file": audio_path.name,
        },
        "model": {
            "asr": "paraformer-large",
            "punc": "ct-punc",
            "device": cfg.device,
        },
        "stats": {
            "segments": len(segments),
            "lines": len([ln for ln in lines if ln.get("text")]),
            "chars": chars,
            "speech_seconds": speech_seconds,
            "coverage_ratio": coverage,
            "chars_per_second": cps,
            "degraded_lines": degraded,
            "recovered_segments": recovered,
            "empty_segments": empty_segments,
            "chained_lines": chained,
        },
        "timing": {
            "total_seconds": round(time.time() - started, 2),
            "decode_seconds": decode_seconds,
            "slice_seconds": slice_seconds,
            "asr_seconds": asr_seconds,
            "punc_seconds": punc_seconds,
            "model_load_seconds": load_seconds,
            "rtf": round(asr_seconds / duration, 5) if duration else 0.0,
        },
        "params": {
            "slice": {
                "threshold_db": float(cfg.get("slice.threshold_db", -28)),
                "min_length_ms": int(cfg.get("slice.min_length_ms", 2000)),
                "min_interval_ms": int(cfg.get("slice.min_interval_ms", 300)),
                "hop_size_ms": int(cfg.get("slice.hop_size_ms", 10)),
                "max_sil_kept_ms": int(cfg.get("slice.max_sil_kept_ms", 500)),
            },
            "segment_max_seconds": cfg.max_seconds,
            "line_max_chars": cfg.max_chars,
        },
        "gaps": gaps,
        "lines": lines,
        "warnings": warnings,
    }
    report("done")
    return result
