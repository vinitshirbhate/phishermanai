from ..limits import MIB

ANDROID = "{http://schemas.android.com/apk/res/android}"


def inspect_manifest(archive, stages, limitations, evidence):
    package = None
    permissions = set()
    manifest = archive.getinfo("AndroidManifest.xml")
    if manifest.file_size <= 2 * MIB:
        try:
            from androguard.core.axml import AXMLPrinter

            root = AXMLPrinter(archive.read(manifest)).get_xml_obj()
            if root is None or root.tag != "manifest":
                raise ValueError("Invalid manifest")
            package = (root.get("package") or "")[:255]
            permissions = {
                name[:255] for item in root
                if item.tag in ("uses-permission", "uses-permission-sdk-23")
                and (name := item.get(ANDROID + "name"))
            }
            for service in root.findall("./application/service"):
                if service.get(ANDROID + "permission") == "android.permission.BIND_ACCESSIBILITY_SERVICE":
                    evidence["accessibility"] = {"kind": "accessibility_service"}
                    break
            stages["manifest"] = "complete"
        except Exception:
            limitations.append("MANIFEST_PARSE_UNAVAILABLE")
    else:
        limitations.append("MANIFEST_BUDGET_EXCEEDED")
    return package, permissions
