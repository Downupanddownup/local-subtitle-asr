# -*- coding: utf-8 -*-
"""配置装载：读 config/default.yaml，路径一律相对仓库根目录解析。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


class Config:
    def __init__(self, data: dict[str, Any]):
        self.raw = data

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        config_path = Path(path) if path else REPO_ROOT / "config" / "default.yaml"
        if not config_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")
        with config_path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls(data)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def path(self, dotted: str, default: str) -> Path:
        value = str(self.get(dotted, default))
        p = Path(value)
        return p if p.is_absolute() else (REPO_ROOT / p)

    @property
    def sample_rate(self) -> int:
        return int(self.get("audio.sample_rate", 16000))

    @property
    def device(self) -> str:
        return str(self.get("model.device", "cuda:0"))

    @property
    def max_seconds(self) -> float:
        return float(self.get("segment.max_seconds", 15))

    @property
    def batch_seconds(self) -> float:
        return float(self.get("asr.batch_seconds", 120))

    @property
    def max_chars(self) -> int:
        return int(self.get("line.max_chars", 18))
