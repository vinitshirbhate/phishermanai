"""Read selected method references from complete, size-bounded DEX samples."""

ANDROID_METHODS = {
    "sms_api_reference": ("Landroid/telephony/SmsManager;", {
        "sendTextMessage", "sendMultipartTextMessage", "sendDataMessage",
    }),
    "telephony_api_reference": ("Landroid/telephony/TelephonyManager;", {
        "getSimOperator", "getSimSerialNumber", "getSubscriberId", "getLine1Number",
    }),
    "webview_bridge_reference": ("Landroid/webkit/WebView;", {"addJavascriptInterface"}),
    "dynamic_loader_api_reference": ("Ldalvik/system/DexClassLoader;", {"<init>"}),
}


def inspect_dex_references(data, location, evidence):
    """Return whether the sample's method table could be inspected."""
    try:
        from androguard.core.dex import DEX

        methods = DEX(data).get_methods()
        for method in methods:
            owner = method.get_class_name()
            name = method.get_name()
            for key, (expected_owner, names) in ANDROID_METHODS.items():
                if owner == expected_owner and name in names:
                    evidence.setdefault(key, {
                        "kind": key, "location": location[:255], "reference": f"{owner}->{name}",
                    })
    except Exception:
        return False
    return True
