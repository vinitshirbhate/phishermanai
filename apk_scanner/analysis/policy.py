"""Deterministic MVP scoring policy."""


RULES = {
    "APK-001": (30, "device_access", "SMS permissions and an accessibility service are declared."),
    "APK-002": (25, "payload", "Installation permission and an opaque asset were found."),
    "APK-005": (20, "payload", "An embedded APK was found."),
    "APK-007": (10, "payload", "An opaque high-entropy asset was found."),
    "APK-009": (15, "identity", "APK signature verification failed."),
}
CAPS = {"device_access": 40, "payload": 40, "identity": 35}


def assess(evidence, matches, complete):
    remaining = CAPS.copy()
    findings = []
    for rule, ids in matches.items():
        if not ids:
            continue
        points, group, summary = RULES[rule]
        applied = min(points, remaining[group])
        if rule == "APK-007" and matches["APK-002"]:
            applied = 0
        remaining[group] -= applied
        findings.append(dict(rule_id=rule, base_points=points, applied_points=applied,
                             evidence_ids=ids, summary=summary))
    score = sum(item["applied_points"] for item in findings)
    if score >= 75:
        verdict = "critical_risk"
    elif score >= 50:
        verdict = "high_risk"
    elif not complete:
        verdict = "inconclusive"
    elif score >= 25:
        verdict = "suspicious"
    else:
        verdict = "low_detected_risk"
    return dict(risk_score=score, verdict=verdict, findings=findings,
                evidence=[dict(evidence_id=key, **item) for key, item in evidence.items()])
