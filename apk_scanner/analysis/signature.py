import re
import shutil
import subprocess


def signature(path, stages, limitations, evidence):
    executable = shutil.which("apksigner")
    if not executable:
        limitations.append("APKSIGNER_UNAVAILABLE")
        return {"status": "unknown", "sha256": []}
    try:
        result = subprocess.run(
            [executable, "verify", "--print-certs", path], capture_output=True,
            text=True, errors="replace", timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        limitations.append("SIGNATURE_TOOL_ERROR")
        return {"status": "unknown", "sha256": []}
    if result.returncode == 0:
        stages["signature"] = "complete"
        return {"status": "valid", "sha256": re.findall(
            r"certificate SHA-256 digest:\s*([0-9a-fA-F]{64})", result.stdout
        )}
    if "DOES NOT VERIFY" in result.stderr:
        stages["signature"] = "complete"
        evidence["signature_failure"] = {"kind": "signature_failure"}
        return {"status": "invalid", "sha256": []}
    limitations.append("SIGNATURE_TOOL_ERROR")
    return {"status": "unknown", "sha256": []}
