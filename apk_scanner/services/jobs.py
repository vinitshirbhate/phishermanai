import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from .state import jobs

workers = asyncio.Semaphore(2)
pending = set()
project_root = Path(__file__).resolve().parents[2]
worker_bootstrap = (
    "import sys; sys.path.insert(0, sys.argv.pop(1)); "
    "from apk_scanner.worker import main; main()"
)


def run_worker(path):
    # Supply only OS runtime settings to the parser subprocess.
    environment = {key: os.environ[key] for key in (
        "PATH", "SYSTEMROOT", "TEMP", "TMP", "JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT", "LOCALAPPDATA",
    )
                   if key in os.environ}
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", worker_bootstrap, str(project_root), str(path)], env=environment,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, check=True,
        )
        if len(result.stdout) > 512 * 1024:
            raise ValueError("Worker output too large")
        report = json.loads(result.stdout)
        if report.get("status") not in {"completed", "partial", "failed"}:
            raise ValueError("Invalid worker status")
        return report
    except (subprocess.SubprocessError, OSError, ValueError, AttributeError):
        return dict(status="failed", reason="WORKER_FAILED", risk_score=None, verdict="inconclusive")


async def process(scan_id, path):
    try:
        async with workers:
            job = jobs.get(scan_id)
            if job is None:
                return
            job["report"]["status"] = "scanning"
            report = await asyncio.to_thread(run_worker, path)
            if scan_id in jobs:
                details = job["report"]["apk_details"] | report.pop("apk_details", {})
                job["report"].update(report, apk_details=details)
    finally:
        path.unlink(missing_ok=True)
