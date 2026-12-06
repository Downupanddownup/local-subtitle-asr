# -*- coding: utf-8 -*-
"""断行：标点分句 + 贪心装行，行宽上限 max_chars。

守恒规则：所有行拼起来必须与输入文本逐字相等（含标点）。
不一致时不报错——整段降级为一行，任务照常成功（v7 的结论）。
"""
from __future__ import annotations

import re

CLAUSE_END = "。！？；…"


def split_clauses(text: str) -> list[str]:
    """先按句末标点切句，再按停顿标点切短语。"""
    text = (text or "").strip()
    if not text:
        return []
    out: list[str] = []
    for sentence in re.findall(r"[^。！？；…]*[。！？；…]?", text):
        sentence = sentence.strip()
        if not sentence:
            continue
        for part in re.findall(r"[^，、：,]*[，、：,]?", sentence):
            part = part.strip()
            if part:
                out.append(part)
    return out


def pack_lines(clauses: list[str], limit: int, min_len: int = 6) -> list[str]:
    """贪心装箱；短行合并，但合并后仍不超过 limit。"""
    lines: list[str] = []
    current = ""
    for clause in clauses:
        if len(clause) > limit:
            if current:
                lines.append(current)
                current = ""
            while len(clause) > limit:
                lines.append(clause[:limit])
                clause = clause[limit:]
            current = clause
            continue
        if not current:
            current = clause
        elif len(current) + len(clause) <= limit:
            current += clause
        else:
            lines.append(current)
            current = clause
    if current:
        lines.append(current)

    merged: list[str] = []
    for line in lines:
        if (
            merged
            and (len(merged[-1]) < min_len or len(line) < min_len)
            and len(merged[-1]) + len(line) <= limit
        ):
            merged[-1] += line
        else:
            merged.append(line)
    return merged


def split_text(text: str, limit: int) -> list[str]:
    return pack_lines(split_clauses(text), limit)


def build_lines(
    segments: list[tuple[float, float, str]],
    max_chars: int,
) -> tuple[list[dict], int]:
    """把 (start, end, text) 段落变成逐行字幕，段内按字数比例分摊时间。"""
    lines: list[dict] = []
    degraded = 0
    for start, end, raw in segments:
        text = (raw or "").strip()
        if not text:
            continue
        pieces = split_text(text, max_chars)
        status = "speech"
        if not pieces or "".join(pieces) != text:
            pieces = [text]
            status = "degraded"
            degraded += 1
        total_chars = max(1, len(text))
        cursor = start
        span = max(0.0, end - start)
        for piece in pieces:
            share = span * len(piece) / total_chars
            line_end = cursor + share
            lines.append({
                "from": round(cursor, 3),
                "to": round(line_end, 3),
                "text": piece,
                "status": status,
            })
            cursor = line_end
        if lines:
            lines[-1]["to"] = round(max(lines[-1]["to"], end), 3)
    return lines, degraded
