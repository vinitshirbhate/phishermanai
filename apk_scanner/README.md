# APK scanner local API

From the repository root, use the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r apk_scanner/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn apk_scanner.api:app --host 127.0.0.1 --port 8001
```

Open [Swagger UI](http://127.0.0.1:8001/docs). Create a token with `POST /api/v1/demo-session`. For submissions and report operations, supply `Authorization: Bearer <token>`.

## MVP layout

- `api.py` assembles the FastAPI app.
- `routes/` contains session and scan endpoints.
- `services/` manages local state and worker jobs.
- `scanner.py` coordinates the static analysis stages.
- `analysis/` contains archive, manifest, asset, signature, and scoring logic.
- `worker.py` is the subprocess entry point.

- `POST /api/v1/scan-apk` accepts multipart fields `file` and `consent_to_processing=true`. Supply an optional `Idempotency-Key` header to reuse a submission on retry.
- `GET /api/v1/scans/{scan_id}` returns progress or a completed, partial, or failed report. Poll at the interval from the submission response.
- `DELETE /api/v1/scans/{scan_id}` removes the report and discards any later result from the active scan.
- `GET /api/v1/health/live` checks API liveness.

### Publisher and recovered APK reports

The worker discovers Android SDK Build Tools through `ANDROID_HOME`, `ANDROID_SDK_ROOT`, or the default Windows SDK directory. The registry records package names and signer fingerprints published on the Groww and Zerodha Kite domains. The report distinguishes a signer match, signer mismatch, and unverified identity. A match establishes identity against that registry snapshot.

For an APK you already recovered independently, use the same upload endpoint with query parameters `recovered_from=<original scan ID>` and `recovered_kind=base` or `split`. Submit each APK separately using the original scan's bearer token. The original report lists the linked scans, and each child has its own evidence, verdict, and owner-submitted provenance. Deleting the original scan also deletes its linked reports.

Selected DEX call sites include caller, target, and bytecode offset. Static correlations with resource strings do not establish that data flowed between them. The scanner does not recover concealed APK bytes.

This local prototype uses in-memory sessions and jobs. It performs static ZIP, manifest, and bounded asset checks. The scanner samples DEX and asset bytes for defanged endpoint hosts and capability clues. Directly readable embedded APKs can include a hash, package name, and requested permissions. Capability observations cite static evidence and do not establish runtime activity. Concealed payload recovery, full DEX analysis, broader publisher coverage, and reputation are pending. Coverage identifies unavailable checks, and incomplete low scores yield an inconclusive verdict.

Use inert fixtures on loopback. The worker subprocess has a timeout and a reduced environment. The production design still requires independent no-network sandboxing and resource limits, durable jobs and report storage, and staging crash cleanup.
