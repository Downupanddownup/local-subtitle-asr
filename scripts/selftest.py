# -*- coding: utf-8 -*-
"""批量自检：同一进程跑多段真实音频，模型只加载一次。"""
import sys
import time
from pathlib import Path

sys.path.insert(0, r"C:\NotSystem\project\local-subtitle-asr")

from app.config import Config
from app.pipeline import process
from app.subtitle.export import write_outputs

SAMPLES = [
    r"C:\NotSystem\GSV_Data\猫诺\原始\【猫诺】十一月玩过的游戏简单评价(2024).aac",
    r"C:\NotSystem\GSV_Data\猫诺\原始\【猫诺】2024年度总结,玩过的单机游戏推荐!感谢大家一年的陪伴!.aac",
    r"C:\NotSystem\GSV_Data\小林\原始音频\天天跑别人窗户外面录音，终于被骂了吧😉.aac",
]

if __name__ == "__main__":
    cfg = Config.load()
    out = Path(r"C:\NotSystem\project\local-subtitle-asr\data\output\selftest")
    for path in SAMPLES:
        t0 = time.time()
        result = process(path, cfg)
        stem = Path(path).stem
        srt, js = write_outputs(out, stem, result)
        s = result["stats"]
        t = result["timing"]
        print(
            "%s | %.1fs | seg=%d lines=%d chars=%d cov=%.2f cps=%.2f | total=%.1fs asr=%.1fs rtf=%.3f | warn=%s"
            % (
                stem[:16], result["audio"]["duration_seconds"], s["segments"], s["lines"],
                s["chars"], s["coverage_ratio"], s["chars_per_second"],
                t["total_seconds"], t["asr_seconds"], t["rtf"],
                ",".join(w["code"] for w in result["warnings"]) or "-",
            )
        )
