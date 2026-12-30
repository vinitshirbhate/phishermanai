import os
import re
import shutil
import subprocess
from pathlib import Path


def verifier_command():
    executable = shutil.which("apksigner")
    if executable and Path(executable).suffix.lower() not in {".bat", ".cmd"}:
        return [executable]
    java_home = os.environ.get("JAVA_HOME")
    java = shutil.which("java", path=str(Path(java_home) / "bin")) if java_home else None
    java = java or shutil.which("java")
    if not java:
        return None
    roots = [Path(os.environ[key]) for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if os.environ.get(key)]
    if local := os.environ.get("LOCALAPPDATA"):
        roots.append(Path(local) / "Android" / "Sdk")
    for root in roots:
        tools = root / "build-tools"
        versions = sorted(
            (path for path in tools.glob("*") if re.fullmatch(r"\d+\.\d+\.\d+", path.name)),
            key=lambda path: tuple(map(int, path.name.split("."))), reverse=True,
        )
        for version in versions:
            jar = version / "lib" / "apksigner.jar"
            if jar.is_file():
                return [java, "-jar", str(jar)]
    return None


def signature(path, stages, limitations, evidence):
    command = verifier_command()
    if not command:
        limitations.append("APKSIGNER_UNAVAILABLE")
        return {"status": "unknown", "sha256": []}
    try:
        result = subprocess.run(
            [*command, "verify", "--print-certs", str(path)], capture_output=True,
            text=True, errors="replace", timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        limitations.append("SIGNATURE_TOOL_ERROR")
        return {"status": "unknown", "sha256": []}
    if result.returncode == 0:
        stages["signature"] = "complete"
        digests = re.findall(
            r"^Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F]{64})\s*$",
            result.stdout, re.MULTILINE,
        )
        return {"status": "valid", "sha256": sorted({digest.lower() for digest in digests})}
    if "DOES NOT VERIFY" in result.stderr:
        stages["signature"] = "complete"
        evidence["signature_failure"] = {"kind": "signature_failure"}
        return {"status": "invalid", "sha256": []}
    limitations.append("SIGNATURE_TOOL_ERROR")
    return {"status": "unknown", "sha256": []}
