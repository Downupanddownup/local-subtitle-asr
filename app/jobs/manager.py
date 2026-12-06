# -*- coding: utf-8 -*-
"""任务队列：单 worker 串行执行；一次只跑一个任务，第二个排队。"""
from __future__ import annotations

import queue
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from app.asr.engine import AsrEngine
from app.audio.loader import AudioDecodeError
from app.config import Config
from app.jobs.store import JobStore
from app.pipeline import process
from app.subtitle.export import write_outputs


class JobManager:
    def __init__(self, cfg: Config, store: JobStore, engine: AsrEngine):
        self.cfg = cfg
        self.store = store
        self.engine = engine
        self.queue: "queue.Queue[str]" = queue.Queue()
        self.current_job: str | None = None
        self.last_error = ""
        self._started_at = time.time()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._worker, name="asr-worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    # -- 对外 --
    def submit(self, job_id: str) -> None:
        self.queue.put(job_id)

    def cancel(self, job_id: str) -> tuple[bool, str]:
        job = self.store.get(job_id)
        if not job:
            return False, "任务不存在"
        if job["status"] != "queued":
            return False, "只有排队中的任务可以取消"
        self.store.update(job_id, status="cancelled", stage="cancelled")
        return True, ""

    def health(self) -> dict[str, Any]:
        if not self.engine.model_loaded:
            status = "loading"
        elif self.current_job:
            status = "busy"
        elif self.last_error:
            status = "error"
        else:
            status = "ready"
        vram = None
        try:
            import torch

            if torch.cuda.is_available():
                vram = round(torch.cuda.memory_allocated() / 1024 / 1024, 1)
        except Exception:
            vram = None
        return {
            "status": status,
            "pid": __import__("os").getpid(),
            "uptime_seconds": round(time.time() - self._started_at, 1),
            "model": {
                "loaded": self.engine.model_loaded,
                "device": self.cfg.device,
                "load_seconds": self.engine.load_seconds,
                "names": ["paraformer-large", "ct-punc"],
            },
            "vram_allocated_mb": vram,
            "queue": {"running": 1 if self.current_job else 0, "pending": self.queue.qsize()},
            "last_error": self.last_error,
        }

    # -- 内部 --
    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                job_id = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            job = self.store.get(job_id)
            if not job or job["status"] != "queued":
                continue
            self._run(job)

    def _run(self, job: dict) -> None:
        job_id = job["id"]
        self.current_job = job_id
        started = time.time()
        self.store.update(job_id, status="running", stage="decode", processed=0, total=0)

        def progress(stage: str, done: int, total: int) -> None:
            self.store.update(
                job_id,
                stage=stage,
                processed=done,
                total=total,
                elapsed=round(time.time() - started, 1),
            )

        try:
            result = process(
                job["stored_path"],
                self.cfg,
                progress=progress,
                job_id=job_id,
                engine=self.engine,
            )
            out_dir = Path(self.cfg.path("paths.data", "data")) / "output"
            srt_path, json_path = write_outputs(out_dir, job_id, result)
            self.store.update(
                job_id,
                status="succeeded",
                stage="done",
                elapsed=round(time.time() - started, 1),
                srt_path=str(srt_path),
                json_path=str(json_path),
            )
        except AudioDecodeError as exc:
            self.last_error = str(exc)
            self.store.update(
                job_id, status="failed", stage="failed",
                error_code="audio_decode_failed", error_message=str(exc),
                elapsed=round(time.time() - started, 1),
            )
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
            self.store.update(
                job_id, status="failed", stage="failed",
                error_code="internal_error", error_message=self.last_error,
                elapsed=round(time.time() - started, 1),
            )
        finally:
            self.current_job = None
