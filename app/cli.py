# -*- coding: utf-8 -*-
"""命令行入口：一个音频进，SRT + JSON 出。

用法：
    runtime\\python.exe -m app.cli <音频路径> -o <输出目录> [--config config/default.yaml]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from app.config import Config
from app.pipeline import process
from app.subtitle.export import write_outputs


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="本地字幕 ASR：音频 → SRT/JSON")
    parser.add_argument("audio", help="音频文件路径（mp3/wav/m4a/aac/flac 等）")
    parser.add_argument("-o", "--out", default="data/output", help="输出目录")
    parser.add_argument("--config", default=None, help="配置文件路径")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    audio = Path(args.audio)
    if not audio.exists():
        print(f"[失败] 音频不存在: {audio}", file=sys.stderr)
        return 2

    cfg = Config.load(args.config)
    started = time.time()

    def progress(stage: str, done: int, total: int) -> None:
        if stage == "asr" and total:
            print(f"\r[识别] {done}/{total} 段", end="", flush=True)
        elif stage == "decode":
            print("[解码] ...", flush=True)
        elif stage == "slice":
            print("[切片] ...", flush=True)
        elif stage == "done":
            print("\r" + " " * 30 + "\r", end="", flush=True)

    result = process(audio, cfg, progress=progress)
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = Path(__file__).resolve().parent.parent / out_dir
    srt_path, json_path = write_outputs(out_dir, audio.stem, result)

    stats = result["stats"]
    timing = result["timing"]
    print(f"段数 {stats['segments']}  行数 {stats['lines']}  字数 {stats['chars']}")
    print(f"覆盖率 {stats['coverage_ratio']:.2f}  识别密度 {stats['chars_per_second']} 字/秒")
    print(f"耗时 {timing['total_seconds']} 秒（模型加载 {timing['model_load_seconds']} 秒，RTF {timing['rtf']}）")
    for warning in result["warnings"]:
        print(f"[告警] {warning['code']}: {warning['detail']}")
    print(f"SRT: {srt_path}")
    print(f"JSON: {json_path}")

    if stats["chars"] == 0:
        print("[提示] 未识别到语音，未产出字幕", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
