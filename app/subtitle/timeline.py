# -*- coding: utf-8 -*-
"""时间轴：记录空档、短空档 chaining。

空档不写进 SRT（写进去也会被解析器丢弃，v10 的结论），只记在 JSON 的 gaps 里，
用 reason 区分"没说话"（silence）和"有声音但没认出来"（unrecognized）。
"""
from __future__ import annotations


def build_gaps(
    segments: list[tuple[float, float, str]],
    duration: float,
    min_record: float,
) -> list[dict]:
    gaps: list[dict] = []
    ordered = sorted(segments, key=lambda x: x[0])

    # 开头留白
    if ordered and ordered[0][0] >= min_record:
        gaps.append({"from": 0.0, "to": round(ordered[0][0], 3), "reason": "silence"})
    # 段间留白与空段
    prev_end = None
    for start, end, text in ordered:
        if prev_end is not None and start - prev_end >= min_record:
            gaps.append({"from": round(prev_end, 3), "to": round(start, 3), "reason": "silence"})
        if not (text or "").strip():
            gaps.append({"from": round(start, 3), "to": round(end, 3), "reason": "unrecognized"})
        prev_end = end if prev_end is None else max(prev_end, end)
    # 结尾留白
    if prev_end is not None and duration - prev_end >= min_record:
        gaps.append({"from": round(prev_end, 3), "to": round(duration, 3), "reason": "silence"})

    merged: list[dict] = []
    for gap in gaps:
        if merged and gap["from"] <= merged[-1]["to"] + 0.05 and gap["reason"] == merged[-1]["reason"]:
            merged[-1]["to"] = max(merged[-1]["to"], gap["to"])
        else:
            merged.append(gap)
    return merged


def close_short_gaps(
    lines: list[dict],
    close_below: float,
    lead: float,
) -> int:
    """短空档把上一条的结束时间延到后一条开始前 lead 秒，避免字幕闪一下。"""
    fixed = 0
    for i in range(len(lines) - 1):
        current, nxt = lines[i], lines[i + 1]
        gap = nxt["from"] - current["to"]
        if 0 < gap < close_below:
            target = nxt["from"] - lead
            if target > current["from"]:
                current["to"] = round(target, 3)
                fixed += 1
    return fixed
