from ..limits import MIB

ANDROID = "{http://schemas.android.com/apk/res/android}"
SMS_PERMISSIONS = {"android.permission." + name for name in ("READ_SMS", "RECEIVE_SMS", "SEND_SMS")}
BOOT_ACTIONS = {"android.intent.action.BOOT_COMPLETED", "android.intent.action.LOCKED_BOOT_COMPLETED"}


def record_manifest_evidence(root, permissions, evidence):
    sms = sorted(permissions & SMS_PERMISSIONS)
    if sms:
        evidence["sms"] = {"kind": "manifest_permission", "permissions": sms}
    if "android.permission.REQUEST_INSTALL_PACKAGES" in permissions:
        evidence["install"] = {
            "kind": "manifest_permission", "permission": "android.permission.REQUEST_INSTALL_PACKAGES",
        }
    for service in root.findall("./application/service"):
        if service.get(ANDROID + "permission") == "android.permission.BIND_ACCESSIBILITY_SERVICE":
            evidence["accessibility"] = {"kind": "accessibility_service"}
            break
    for receiver in root.findall("./application/receiver"):
        component = (receiver.get(ANDROID + "name") or "")[:255]
        actions = {action.get(ANDROID + "name") for action in receiver.findall("./intent-filter/action")}
        if boot := sorted(actions & BOOT_ACTIONS):
            evidence.setdefault("boot_receiver", dict(kind="boot_receiver", component=component, actions=boot))
        if (
            receiver.get(ANDROID + "permission") == "android.permission.BIND_DEVICE_ADMIN"
            and "android.app.action.DEVICE_ADMIN_ENABLED" in actions
            and any(item.get(ANDROID + "name") == "android.app.device_admin"
                    for item in receiver.findall("./meta-data"))
        ):
            evidence.setdefault("device_admin", dict(kind="device_admin", component=component))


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
            record_manifest_evidence(root, permissions, evidence)
            stages["manifest"] = "complete"
        except Exception:
            limitations.append("MANIFEST_PARSE_UNAVAILABLE")
    else:
        limitations.append("MANIFEST_BUDGET_EXCEEDED")
    return package, permissions
