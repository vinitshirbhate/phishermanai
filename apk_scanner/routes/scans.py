import asyncio
import hashlib
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile

from ..limits import MIB
from ..services.jobs import pending, process
from ..services.state import jobs, report_ttl, sessions
from .sessions import owner

router = APIRouter()


def accepted(job):
    scan_id = job["report"]["scan_id"]
    url = f"/api/v1/scans/{scan_id}"
    return JSONResponse(dict(scan_id=scan_id, status=job["report"]["status"], scan_type="apk",
                             status_url=url, poll_after_seconds=2),
                        status_code=202, headers={"Location": url})


@router.post(
    "/api/v1/scan-apk",
    status_code=202,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file", "consent_to_processing"],
                        "properties": {
                            "file": {"type": "string", "format": "binary"},
                            "consent_to_processing": {"type": "boolean"},
                        },
                    },
                },
            },
        },
    },
)
async def submit(request: Request, token: str = Depends(owner)):
    now = time.monotonic()
    uploads = sessions[token]["uploads"]
    uploads[:] = [entry for entry in uploads if entry > now - 60]
    if len(uploads) >= 5:
        raise HTTPException(429, "Upload rate limit reached.", headers={"Retry-After": "60"})
    uploads.append(now)
    if len(pending) >= 52 or len(jobs) >= 1000:
        raise HTTPException(503, "Local scan capacity reached.")
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data;"):
        raise HTTPException(400, "Expected a multipart upload.")
    key = request.headers.get("Idempotency-Key")
    if key is not None and not 1 <= len(key) <= 128:
        raise HTTPException(422, "Invalid idempotency key.")
    path = None
    handed_off = False
    try:
        async with request.form(max_files=1, max_fields=1, max_part_size=4096) as form:
            upload = form.get("file")
            if not isinstance(upload, UploadFile) or not (upload.filename or "").lower().endswith(".apk"):
                raise HTTPException(415, "Upload one .apk file using the file field.")
            if str(form.get("consent_to_processing")).lower() != "true":
                raise HTTPException(403, "Processing consent is required.")
            if await upload.read(4) != b"PK\x03\x04":
                raise HTTPException(415, "The file does not start with an APK ZIP header.")
            await upload.seek(0)
            digest = hashlib.sha256()
            size = 0
            with tempfile.NamedTemporaryFile(prefix="apk-scanner-", suffix=".apk", delete=False) as staged:
                path = Path(staged.name)
                while chunk := await upload.read(MIB):
                    size += len(chunk)
                    if size > 50 * MIB:
                        raise HTTPException(413, "APK exceeds the 50 MiB limit.")
                    digest.update(chunk)
                    staged.write(chunk)
            sha256 = digest.hexdigest()
        if key is not None:
            for job in jobs.values():
                if job["owner"] == token and job["key"] == key:
                    if job["report"]["apk_details"]["sha256"] != sha256:
                        raise HTTPException(409, "This key belongs to a different APK.")
                    return accepted(job)
        if len(pending) >= 52 or len(jobs) >= 1000:
            raise HTTPException(503, "Local scan capacity reached.")
        scan_id = uuid4().hex
        job = {"owner": token, "key": key, "expires": now + report_ttl, "report": dict(
            scan_id=scan_id, scan_type="apk", status="queued", risk_score=None,
            apk_details=dict(sha256=sha256, size_bytes=size))}
        jobs[scan_id] = job
        task = asyncio.create_task(process(scan_id, path))
        pending.add(task)
        task.add_done_callback(pending.discard)
        handed_off = True
        return accepted(job)
    finally:
        if path is not None and not handed_off:
            path.unlink(missing_ok=True)


def owned_job(scan_id, token):
    job = jobs.get(scan_id)
    if job is None or job["owner"] != token:
        raise HTTPException(404, "Scan not found.")
    return job


@router.get("/api/v1/scans/{scan_id}")
async def retrieve(scan_id: str, token: str = Depends(owner)):
    return owned_job(scan_id, token)["report"]


@router.delete("/api/v1/scans/{scan_id}", status_code=202)
async def delete(scan_id: str, token: str = Depends(owner)):
    owned_job(scan_id, token)
    del jobs[scan_id]
    return {"status": "deleted"}
