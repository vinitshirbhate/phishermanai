"""Compare verified APK signers with a reviewed package registry."""

import json
from pathlib import Path

REGISTRY_VERSION = "2026-12-31"
REGISTRY = json.loads(Path(__file__).with_name("publishers.json").read_text(encoding="utf-8"))


def identify_publisher(package, signing):
    reference = REGISTRY.get(package)
    identity = {"status": "unverified", "registry_version": REGISTRY_VERSION}
    if reference is None:
        return dict(identity, reason="PACKAGE_NOT_IN_REGISTRY")
    identity.update(publisher=reference["publisher"], source=reference["source"])
    digests = set(signing["sha256"])
    if signing["status"] != "valid" or not digests:
        return dict(identity, reason="VERIFIED_SIGNER_UNAVAILABLE")
    # Each published fingerprint is a trusted single-signer alternative.
    if len(digests) != 1:
        return dict(identity, reason="MULTIPLE_SIGNERS_UNREVIEWED")
    status = "verified_match" if digests <= set(reference["sha256"]) else "signer_mismatch"
    return dict(identity, status=status)
