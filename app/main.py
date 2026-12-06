# -*- coding: utf-8 -*-
"""服务入口：单实例、模型常驻、任务队列、静态页面。

启动：
    runtime\\python.exe -m app.main
或  scripts\\start.ps1
"""
from __future__ import annotations

import socket
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.asr.engine import AsrEngine
from app.config import REPO_ROOT, Config
from app.jobs.manager import JobManager
from app.jobs.store import JobStore


def _port_available(host: str, port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def create_app(cfg: Config) -> FastAPI:
    data_dir = Path(cfg.path("paths.data", "data"))
    data_dir.mkdir(parents=True, exist_ok=True)

    store = JobStore(data_dir / "jobs.db")
    interrupted = store.mark_interrupted()
    engine = AsrEngine(cfg)
    manager = JobManager(cfg, store, engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # 模型在后台线程加载，/health 期间能报 loading，不至于让人以为死了
        threading.Thread(
            target=lambda: _safe_load(engine, manager),
            name="model-loader",
            daemon=True,
        ).start()
        manager.start()
        print(f"[启动] 已中断 {interrupted} 个上次未完成的任务")
        yield
        manager.stop()

    app = FastAPI(
        title="local-subtitle-asr",
        version="1.0.0",
        description="本地中文语音识别字幕服务：音频进，SRT/JSON 出。",
        lifespan=lifespan,
    )
    app.state.cfg = cfg
    app.state.store = store
    app.state.manager = manager

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)

    web_dir = REPO_ROOT / "web"
    if web_dir.exists():
        app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")
    return app


def _safe_load(engine: AsrEngine, manager: JobManager) -> None:
    try:
        seconds = engine.load()
        print(f"[启动] 模型加载完成，用时 {seconds} 秒")
    except Exception as exc:  # noqa: BLE001
        manager.last_error = f"模型加载失败: {exc}"
        print(f"[错误] {manager.last_error}", file=sys.stderr)


def main() -> int:
    cfg = Config.load()
    host = str(cfg.get("server.host", "127.0.0.1"))
    port = int(cfg.get("server.port", 18765))

    if not _port_available(host, port):
        print(f"[退出] 端口 {port} 已被占用：本服务是单实例，已有实例在运行。", file=sys.stderr)
        return 1

    lock = Path(cfg.path("paths.data", "data")) / "service.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(__import__("os").getpid()), encoding="utf-8")

    app = create_app(cfg)
    print(f"[启动] http://{host}:{port}  文档 /openapi.json")
    uvicorn.run(app, host=host, port=port, log_level="info", access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
