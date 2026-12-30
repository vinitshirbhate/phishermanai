import stat
from pathlib import PurePosixPath

from ..limits import MIB


def inspect_archive(archive):
    entries = archive.infolist()
    if len(entries) > 10_000 or sum(entry.file_size for entry in entries) > 250 * MIB:
        raise ValueError("ARCHIVE_BUDGET_EXCEEDED")
    names = set()
    for entry in entries:
        name = entry.orig_filename
        path = PurePosixPath(name)
        canonical = path.as_posix().casefold()
        if (
            path.is_absolute() or ".." in path.parts or ":" in name
            or "\\" in name or "\x00" in name or canonical in names
            or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1
        ):
            raise ValueError("UNSAFE_ARCHIVE_ENTRY")
        if entry.file_size > 64 * MIB or entry.file_size > 200 * max(1, entry.compress_size):
            raise ValueError("ARCHIVE_BUDGET_EXCEEDED")
        names.add(canonical)
    if "AndroidManifest.xml" not in archive.namelist():
        raise ValueError("MANIFEST_MISSING")
    return entries
