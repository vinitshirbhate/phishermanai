"""Extract bounded, inert indicators from readable APK bytes."""

import re
from urllib.parse import urlsplit

URL = re.compile(rb'https?://[A-Za-z0-9.\-]+(?::[0-9]{1,5})?(?:/[^\s<>"\x00-\x20]{0,256})?', re.I)
HINTS = {
    "pin_prompt_text": (b"secure keypad", b"enter upi pin"),
    "sms_related_path": (b"/sms/batch",),
    "pin_related_path": (b"/pin-data",),
    "sim_related_path": (b"/devices/sim-info",),
    "dynamic_loading_reference": (b"Ldalvik/system/DexClassLoader;", b"Ldalvik/system/InMemoryDexClassLoader;"),
}


def inspect_strings(sample, location, evidence):
    """Record static string sightings without making network requests."""
    location = location[:255]
    lowered = sample.lower()
    for kind, markers in HINTS.items():
        if any(marker.lower() in lowered for marker in markers):
            evidence.setdefault(kind, {"kind": kind, "location": location})

    hosts = {
        item["host"] for item in evidence.values() if item["kind"] == "endpoint_host"
    }
    for match in URL.finditer(sample):
        if len(hosts) >= 20:
            break
        host = urlsplit(match.group().decode("ascii", errors="replace")).hostname
        if not host or "." not in host or len(host) > 253:
            continue
        host = host.rstrip(".").replace(".", "[.]")
        if "[.]" in host and host not in hosts:
            hosts.add(host)
            evidence[f"host_{len(hosts)}"] = {
                "kind": "endpoint_host", "location": location, "host": host,
            }


def describe_capabilities(evidence):
    summaries = {
        "sms": "The manifest requests SMS access. This does not establish that messages were read or sent.",
        "accessibility": "The manifest declares an accessibility service. Its enablement and use were not observed.",
        "install": "The manifest requests permission to install packages.",
        "boot_receiver": "A receiver declares a boot intent. Startup execution was not observed.",
        "device_admin": "A receiver declares Android device administration. Activation was not observed.",
        "pin_prompt_text": "Readable content contains PIN-prompt text. Credential collection is unverified.",
        "sms_related_path": "A string resembles an SMS-related API path. Data transmission is unverified.",
        "pin_related_path": "A string resembles a PIN-related API path. Its use is unverified.",
        "sim_related_path": "A string resembles a SIM-information API path. Its use is unverified.",
        "dynamic_loading_reference": "Readable DEX bytes reference a dynamic class loader.",
        "sms_api_reference": "The DEX method table references an Android SMS send API. Invocation was not established.",
        "telephony_api_reference": "The DEX method table references a SIM or subscriber information API.",
        "webview_bridge_reference": "The DEX method table references a WebView JavaScript bridge. Data handling is unverified.",
        "dynamic_loader_api_reference": "The DEX method table references a dynamic class loader constructor.",
        "sms_api_reference_call_site": "DEX bytecode contains an invocation of an Android SMS send API. Execution was not observed.",
        "telephony_api_reference_call_site": "DEX bytecode invokes a SIM or subscriber information API. Execution was not observed.",
        "webview_bridge_reference_call_site": "DEX bytecode invokes WebView JavaScript bridge registration. Exposed data is unverified.",
        "dynamic_loader_api_reference_call_site": "DEX bytecode invokes a dynamic class loader constructor. The loaded content is unverified.",
        "embedded": "An embedded archive contains a binary Android manifest.",
        "opaque": "An opaque asset warrants deeper inspection. Its contents are unknown.",
    }
    observations = [
        {"summary": summary, "evidence_ids": [key], "basis": "static_observation"}
        for key, summary in summaries.items() if key in evidence
    ]
    correlations = (
        (("sms", "sms_related_path"),
         "SMS permissions and an SMS-related API path occur in the same APK. This suggests possible SMS handling and reporting; data flow is unverified."),
        (("pin_prompt_text", "pin_related_path"),
         "PIN-prompt text and a PIN-related API path occur in the same APK. Investigate possible PIN collection; the link between the two is unverified."),
        (("sms", "sms_api_reference"),
         "SMS permissions and an Android SMS send API reference occur in the same APK. Message sending was not observed."),
        (("pin_prompt_text", "pin_related_path", "webview_bridge_reference_call_site"),
         "PIN-prompt text, a PIN-related API path and WebView bridge registration occur in the same APK. No data flow between them was established."),
    )
    for ids, summary in correlations:
        if all(key in evidence for key in ids):
            observations.append(dict(summary=summary, evidence_ids=list(ids), basis="static_correlation"))
    return observations
