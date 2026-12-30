"""Read selected method references and call sites from size-bounded DEX samples."""

from itertools import chain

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
METHOD_KEYS = {
    (owner, name): key for key, (owner, names) in ANDROID_METHODS.items() for name in names
}
INVOKE_OPCODES = {*range(0x6E, 0x73), *range(0x74, 0x79)}
INSTRUCTION_LIMIT = 100_000


def inspect_call_sites(dex, references, location, evidence):
    if not references:
        return None
    instructions = chain.from_iterable(
        ((method, offset, instruction) for offset, instruction in method.get_instructions_idx())
        for method in dex.get_encoded_methods()
    )
    for index, (method, offset, instruction) in enumerate(instructions):
        if index >= INSTRUCTION_LIMIT:
            return "DEX_INSTRUCTION_BUDGET_EXCEEDED"
        if instruction.get_op_value() not in INVOKE_OPCODES:
            continue
        reference = references.get(instruction.get_ref_kind())
        if reference is None:
            continue
        key, target = reference
        evidence.setdefault(key + "_call_site", {
            "kind": "dex_call_site", "location": location,
            "caller": f"{method.get_class_name()}->{method.get_name()}"[:255],
            "target": target, "bytecode_offset": offset, "reference_evidence_id": key,
        })
    return None


def inspect_dex_references(data, location, evidence):
    """Return a coverage limitation when a DEX scan could not finish."""
    try:
        from androguard.core.dex import DEX

        dex = DEX(data)
        references = {}
        location = location[:255]
        for index, method in enumerate(dex.get_methods()):
            owner = method.get_class_name()
            name = method.get_name()
            if key := METHOD_KEYS.get((owner, name)):
                target = f"{owner}->{name}"
                references[index] = (key, target)
                evidence.setdefault(key, {"kind": key, "location": location, "reference": target})
        return inspect_call_sites(dex, references, location, evidence)
    except Exception:
        return "DEX_METHOD_OR_CODE_UNREADABLE"
