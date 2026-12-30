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
        "pin_prompt_text": "Readable content contains PIN-prompt text. Credential collection is unverified.",
        "sms_related_path": "A string resembles an SMS-related API path. Data transmission is unverified.",
        "pin_related_path": "A string resembles a PIN-related API path. Its use is unverified.",
        "sim_related_path": "A string resembles a SIM-information API path. Its use is unverified.",
        "dynamic_loading_reference": "Readable DEX bytes reference a dynamic class loader.",
        "embedded": "An embedded archive contains a binary Android manifest.",
        "opaque": "An opaque asset warrants deeper inspection. Its contents are unknown.",
    }
    return [
        {"summary": summary, "evidence_ids": [key]}
        for key, summary in summaries.items() if key in evidence
    ]
