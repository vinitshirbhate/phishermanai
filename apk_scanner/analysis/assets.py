import hashlib
import math
import re
import zipfile
from collections import Counter
from io import BytesIO

from ..limits import MIB
from .archive import inspect_archive
from .indicators import inspect_strings
from .manifest import inspect_manifest


def inspect_assets(archive, entries, stages, limitations, evidence):
    native_count = 0
    dex_count = 0
    sampled = 0
    nested = 0
    dex_bytes_left = 8 * MIB
    stages["assets"] = "complete"
    for entry in entries:
        name = entry.filename
        if re.fullmatch(r"classes\d*\.dex", name):
            dex_count += 1
            read_size = min(entry.file_size, MIB, dex_bytes_left)
            if read_size:
                with archive.open(entry) as stream:
                    inspect_strings(stream.read(read_size), name, evidence)
                dex_bytes_left -= read_size
        if name.startswith("lib/") and name.endswith(".so"):
            native_count += 1
        if entry.is_dir() or not name.startswith(("assets/", "res/raw/")):
            continue
        if sampled >= 128:
            stages["assets"] = "partial"
            continue
        sampled += 1
        with archive.open(entry) as stream:
            sample = stream.read(32768)
        if sample.startswith(b"PK\x03\x04"):
            if nested >= 3 or entry.file_size > 2 * MIB:
                stages["assets"] = "partial"
                continue
            nested += 1
            try:
                bundle = archive.read(entry)
                with zipfile.ZipFile(BytesIO(bundle)) as inner:
                    inspect_archive(inner)
                    metadata = inner.getinfo("AndroidManifest.xml")
                    with inner.open(metadata) as stream:
                        binary_xml = stream.read(4) == b"\x03\x00\x08\x00"
                    if binary_xml:
                            inner_evidence = {}
                            package, permissions = inspect_manifest(inner, {}, [], inner_evidence)
                            key = "embedded" if "embedded" not in evidence else f"embedded_{nested}"
                            evidence[key] = dict(
                                kind="embedded_apk", location=name[:255],
                                sha256=hashlib.sha256(bundle).hexdigest(),
                                package_name=package, permissions=sorted(permissions)[:100],
                            )
            except (KeyError, ValueError, zipfile.BadZipFile, OSError):
                continue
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
    if stages["assets"] == "partial":
        limitations.append("ASSET_INSPECTION_BUDGET_EXCEEDED")
    stages["dex"] = "partial" if dex_count else "not_applicable"
    return dex_count, native_count
