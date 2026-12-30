import hashlib
import math
import re
import zipfile
from collections import Counter
from io import BytesIO

from ..limits import MIB
from .archive import inspect_archive
from .dex import inspect_dex_references
from .indicators import describe_capabilities, inspect_strings
from .manifest import inspect_manifest


def inspect_embedded(bundle):
    """Inspect one readable inner APK without following further archives."""
    with zipfile.ZipFile(BytesIO(bundle)) as inner:
        entries = inspect_archive(inner)
        with inner.open("AndroidManifest.xml") as stream:
            if stream.read(4) != b"\x03\x00\x08\x00":
                return None
        evidence = {}
        stages = {}
        limitations = []
        package, permissions = inspect_manifest(inner, stages, limitations, evidence)
        budget = MIB
        dex_parses_left = 4
        for entry in entries:
            name = entry.filename
            is_dex = re.fullmatch(r"classes\d*\.dex", name) is not None
            if entry.is_dir() or not (
                is_dex or name.startswith(("assets/", "res/raw/"))
            ):
                continue
            read_size = min(entry.file_size, 32768, budget)
            if read_size < entry.file_size:
                if "EMBEDDED_STRING_SAMPLING_LIMIT" not in limitations:
                    limitations.append("EMBEDDED_STRING_SAMPLING_LIMIT")
            if read_size:
                with inner.open(entry) as stream:
                    sample = stream.read(read_size)
                budget -= len(sample)
                if not sample.startswith(b"PK\x03\x04"):
                    inspect_strings(sample, name, evidence)
                if is_dex and dex_parses_left and len(sample) == entry.file_size:
                    dex_parses_left -= 1
                    if not inspect_dex_references(sample, name, evidence):
                        if "DEX_METHOD_TABLE_UNREADABLE" not in limitations:
                            limitations.append("DEX_METHOD_TABLE_UNREADABLE")
                elif is_dex and "DEX_METHOD_TABLE_BUDGET_EXCEEDED" not in limitations:
                    limitations.append("DEX_METHOD_TABLE_BUDGET_EXCEEDED")
        return dict(
            sha256=hashlib.sha256(bundle).hexdigest(),
            package_name=package,
            permissions=sorted(permissions)[:100],
            evidence=[dict(evidence_id=key, **item) for key, item in evidence.items()],
            capability_observations=describe_capabilities(evidence),
            limitations=limitations,
        )


def inspect_assets(archive, entries, stages, limitations, evidence):
    native_count = 0
    dex_count = 0
    sampled = 0
    nested = 0
    dex_bytes_left = 8 * MIB
    dex_parses_left = 8
    stages["assets"] = "complete"
    for entry in entries:
        name = entry.filename
        if re.fullmatch(r"classes\d*\.dex", name):
            dex_count += 1
            read_size = min(entry.file_size, MIB, dex_bytes_left)
            if read_size:
                with archive.open(entry) as stream:
                    sample = stream.read(read_size)
                inspect_strings(sample, name, evidence)
                dex_bytes_left -= len(sample)
                if dex_parses_left and len(sample) == entry.file_size:
                    dex_parses_left -= 1
                    if not inspect_dex_references(sample, name, evidence):
                        if "DEX_METHOD_TABLE_UNREADABLE" not in limitations:
                            limitations.append("DEX_METHOD_TABLE_UNREADABLE")
                    continue
            if "DEX_METHOD_TABLE_BUDGET_EXCEEDED" not in limitations:
                limitations.append("DEX_METHOD_TABLE_BUDGET_EXCEEDED")
        if name.startswith("lib/") and name.endswith(".so"):
            native_count += 1
        if entry.is_dir() or not name.startswith(("assets/", "res/raw/")):
            continue
        if sampled >= 128:
            stages["assets"] = "partial"
            if "ASSET_INSPECTION_BUDGET_EXCEEDED" not in limitations:
                limitations.append("ASSET_INSPECTION_BUDGET_EXCEEDED")
            continue
        sampled += 1
        with archive.open(entry) as stream:
            sample = stream.read(32768)
        if sample.startswith(b"PK\x03\x04"):
            if nested >= 3 or entry.file_size > 2 * MIB:
                stages["assets"] = "partial"
                if "ASSET_INSPECTION_BUDGET_EXCEEDED" not in limitations:
                    limitations.append("ASSET_INSPECTION_BUDGET_EXCEEDED")
                continue
            nested += 1
            try:
                report = inspect_embedded(archive.read(entry))
            except (KeyError, ValueError, zipfile.BadZipFile, OSError):
                stages["assets"] = "partial"
                if "NESTED_ARCHIVE_INSPECTION_FAILED" not in limitations:
                    limitations.append("NESTED_ARCHIVE_INSPECTION_FAILED")
                continue
            if report is not None:
                key = "embedded" if "embedded" not in evidence else f"embedded_{nested}"
                evidence[key] = dict(kind="embedded_apk", location=name[:255], **report)
            continue
        inspect_strings(sample, name, evidence)
        if len(sample) >= 16384 and not (
            sample.startswith((b"\x89PNG", b"\xff\xd8", b"GIF8", b"RIFF", b"OggS", b"\x1f\x8b"))
            or sample[4:8] == b"ftyp"
        ):
            entropy = -sum((count / len(sample)) * math.log2(count / len(sample))
                           for count in Counter(sample).values())
            if entropy >= 7.5:
                evidence.setdefault("opaque", dict(kind="opaque_asset", location=name[:255],
                                                   entropy_bits_per_byte=round(entropy, 3)))
    stages["dex"] = "partial" if dex_count else "not_applicable"
    return dex_count, native_count
