# -*- coding: utf-8 -*-
"""批量自检：同一进程跑多段音频，模型只加载一次。

用法（在仓库根目录）：
    .\\runtime\\python.exe scripts\\selftest.py <音频1> [音频2 ...]

结果写到 data/output/selftest/，并在控制台打印每段的段数/行数/覆盖率/耗时。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Config
from app.pipeline import process
from app.subtitle.export import write_outputs


def main(argv: list[str]) -> int:
    samples = [Path(p) for p in argv]
    if not samples:
        print("用法: selftest.py <音频1> [音频2 ...]")
        return 2
    missing = [p for p in samples if not p.exists()]
    if missing:
        for p in missing:
            print(f"文件不存在: {p}")
        return 2

    cfg = Config.load()
    out = ROOT / "data" / "output" / "selftest"
    for path in samples:
        started = time.time()
        result = process(str(path), cfg)
        write_outputs(out, path.stem, result)
        stats, timing = result["stats"], result["timing"]
        warnings = ",".join(w["code"] for w in result["warnings"]) or "-"
        print(
            "%s | %.1fs | seg=%d lines=%d chars=%d cov=%.2f cps=%.2f | total=%.1fs rtf=%.3f | warn=%s"
            % (
                path.name,
                result["audio"]["duration_seconds"],
                stats["segments"], stats["lines"], stats["chars"],
                stats["coverage_ratio"], stats["chars_per_second"],
                timing["total_seconds"], timing["rtf"], warnings,
            )
        )
        print(f"  -> {out / (path.stem + '.srt')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
