# -*- coding: utf-8 -*-
"""用 UTF-8 源码传中文路径，避开 PowerShell 命令行编码问题。仅供本次自检使用。"""
import sys

sys.path.insert(0, r"C:\NotSystem\project\local-subtitle-asr")
from app.cli import main  # noqa: E402

AUDIO = r"C:\NotSystem\GSV_Data\猫诺\原始\【猫诺】十一月玩过的游戏简单评价(2024).aac"

if __name__ == "__main__":
    raise SystemExit(main([AUDIO, "-o", "data/output/test"]))
