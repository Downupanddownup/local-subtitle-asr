# -*- coding: utf-8 -*-
"""导出：SRT 只含语音文本；JSON 带统计、空档、告警。"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def format_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rest = divmod(total_ms, 3600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, ms = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def to_srt(lines: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    index = 0
    for line in lines:
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        index += 1
        blocks.append(
            f"{index}\n{format_timestamp(line['from'])} --> {format_timestamp(line['to'])}\n{text}\n"
        )
    return "\n".join(blocks)


def write_outputs(
    out_dir: Path,
    stem: str,
    result: dict[str, Any],
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path = out_dir / f"{stem}.srt"
    json_path = out_dir / f"{stem}.json"
    srt_path.write_text(to_srt(result.get("lines", [])), encoding="utf-8")
    import json

    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return srt_path, json_path
