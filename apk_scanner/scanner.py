"""Orchestrate bounded static analysis and build the scan report."""

import zipfile

from .analysis.archive import inspect_archive
from .analysis.assets import inspect_assets
from .analysis.indicators import describe_capabilities
from .analysis.manifest import inspect_manifest
from .analysis.policy import assess
from .analysis.signature import signature


def scan(path):
    stages = dict.fromkeys(("archive", "manifest", "signature", "dex", "assets"), "skipped")
    limitations = ["RUNTIME_BEHAVIOR_NOT_OBSERVED", "DEX_BEHAVIOR_ANALYSIS_UNAVAILABLE",
                   "BRAND_AND_REPUTATION_UNAVAILABLE"]
    evidence = {}
    with zipfile.ZipFile(path) as archive:
        entries = inspect_archive(archive)
        stages["archive"] = "complete"
        package, permissions = inspect_manifest(archive, stages, limitations, evidence)
        dex_count, native_count = inspect_assets(archive, entries, stages, limitations, evidence)

    signing = signature(path, stages, limitations, evidence)
    sms = sorted(permissions & {"android.permission.READ_SMS", "android.permission.RECEIVE_SMS",
                               "android.permission.SEND_SMS"})
    if sms:
        evidence["sms"] = {"kind": "manifest_permission", "permissions": sms}
    if "android.permission.REQUEST_INSTALL_PACKAGES" in permissions:
        evidence["install"] = {"kind": "manifest_permission",
                               "permission": "android.permission.REQUEST_INSTALL_PACKAGES"}
    matches = {
        "APK-001": ["sms", "accessibility"] if {"sms", "accessibility"} <= evidence.keys() else [],
        "APK-002": ["install", "opaque"] if {"install", "opaque"} <= evidence.keys() else [],
        "APK-005": ["embedded"] if "embedded" in evidence else [],
        "APK-007": ["opaque"] if "opaque" in evidence else [],
        "APK-009": ["signature_failure"] if "signature_failure" in evidence else [],
    }
    complete = all(stage in ("complete", "not_applicable") for stage in stages.values())
    report = assess(evidence, matches, complete)
    guidance = "Do not install until you verify the publisher through an official source."
    if report["verdict"] == "low_detected_risk":
        guidance = "Few indicators were found. Verify the official source before installing."
    if "opaque" in evidence:
        limitations.append("OPAQUE_ASSET_CONTENTS_UNKNOWN")
    return dict(**report, status="completed" if complete else "partial",
                coverage=dict(mandatory_complete=complete, stages=stages, limitations=limitations),
                apk_details=dict(package_name=package, permissions=sorted(permissions)[:500],
                                 signature=signing, dex_files=dex_count, native_libraries=native_count),
                capability_observations=describe_capabilities(evidence),
                explanation=dict(source="template", summary=guidance), policy_version="local-1")
