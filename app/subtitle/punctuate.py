# -*- coding: utf-8 -*-
"""标点模型：单独一道，把 ASR 的裸文本补上标点。"""
from __future__ import annotations

from app.asr.engine import AsrEngine


def apply(engine: AsrEngine, texts: list[str]) -> list[str]:
    return engine.punctuate(texts)
