# -*- coding: utf-8 -*-
"""把带中文名的样本复制成 ASCII 名，方便 curl 上传自检。"""
import shutil
from pathlib import Path

PAIRS = [
    (r"C:\NotSystem\GSV_Data\猫诺\原始\【猫诺】十一月玩过的游戏简单评价(2024).aac", "sample_a.aac"),
    (r"C:\NotSystem\GSV_Data\猫诺\原始\【猫诺】2024年度总结,玩过的单机游戏推荐!感谢大家一年的陪伴!.aac", "sample_b.aac"),
]

dst_dir = Path(r"C:\NotSystem\project\local-subtitle-asr\data\samples")
dst_dir.mkdir(parents=True, exist_ok=True)
for src, name in PAIRS:
    dst = dst_dir / name
    if not dst.exists():
        shutil.copy2(src, dst)
    print(dst, dst.stat().st_size)
