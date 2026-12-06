# -*- coding: utf-8 -*-
"""HTTP 接口：/health、/v1/jobs（含列表/详情/结果/取消）。"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from app.jobs.manager import JobManager

router = APIRouter()

_MEDIA = {"srt": "application/x-subrip", "json": "application/json"}


def _manager(request: Request) -> JobManager:
    return request.app.state.manager


@router.get("/health")
def health(request: Request):
    return _manager(request).health()


@router.post("/v1/jobs")
async def create_job(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("zh-CN"),
):
    manager = _manager(request)
    cfg = request.app.state.cfg
    job_id = uuid.uuid4().hex[:12]

    ext = Path(file.filename or "").suffix.lower() or ".bin"
    incoming = Path(cfg.path("paths.data", "data")) / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    dest = incoming / f"{job_id}{ext}"

    max_bytes = int(cfg.get("upload.max_mb", 500)) * 1024 * 1024
    size = 0
    with dest.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"文件超过 {max_bytes // 1024 // 1024} MB 上限")
            out.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="上传文件为空")

    request.app.state.store.create(job_id, file.filename or dest.name, str(dest))
    manager.submit(job_id)
    return {"job_id": job_id, "status": "queued", "size_bytes": size, "language": language}


@router.get("/v1/jobs")
def list_jobs(request: Request, limit: int = 20):
    limit = max(1, min(limit, 100))
    rows = request.app.state.store.list(limit)
    return {"jobs": [_public(row) for row in rows]}


@router.get("/v1/jobs/{job_id}")
def get_job(request: Request, job_id: str):
    job = request.app.state.store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _public(job)


@router.get("/v1/jobs/{job_id}/result")
def get_result(request: Request, job_id: str, format: str = "json"):
    job = request.app.state.store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")
    if job["status"] != "succeeded":
        raise HTTPException(status_code=409, detail=f"任务状态为 {job['status']}，结果不可用")
    fmt = format.lower()
    if fmt not in _MEDIA:
        raise HTTPException(status_code=400, detail="format 只支持 json / srt")
    path = job["srt_path"] if fmt == "srt" else job["json_path"]
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="结果文件不存在")
    return FileResponse(path, media_type=_MEDIA[fmt], filename=f"{job_id}.{fmt}")


@router.delete("/v1/jobs/{job_id}")
def cancel_job(request: Request, job_id: str):
    ok, reason = _manager(request).cancel(job_id)
    if not ok:
        raise HTTPException(status_code=409, detail=reason)
    return {"job_id": job_id, "status": "cancelled"}


def _public(row: dict) -> dict:
    percent = 0.0
    if row.get("total"):
        percent = round(100.0 * row.get("processed", 0) / row["total"], 1)
    return {
        "job_id": row["id"],
        "filename": row["filename"],
        "status": row["status"],
        "stage": row["stage"],
        "processed": row["processed"],
        "total": row["total"],
        "percent": percent,
        "elapsed_seconds": row["elapsed"],
        "error_code": row["error_code"],
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "has_srt": bool(row["srt_path"]),
        "has_json": bool(row["json_path"]),
    }
