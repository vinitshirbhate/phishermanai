import json
import sys
import zipfile

from .scanner import scan


def main():
    try:
        output = scan(sys.argv[1])
    except (ValueError, zipfile.BadZipFile, OSError) as exc:
        code = str(exc) if str(exc) in {
            "ARCHIVE_BUDGET_EXCEEDED", "UNSAFE_ARCHIVE_ENTRY", "MANIFEST_MISSING"
        } else "INVALID_ARCHIVE"
        output = dict(status="failed", reason=code, risk_score=None, verdict="inconclusive")
    print(json.dumps(output))



if __name__ == "__main__":
    main()
