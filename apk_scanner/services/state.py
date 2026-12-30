import time


jobs = {}
sessions = {}
report_ttl = 7 * 24 * 3600


def expire():
    now = time.monotonic()
    for key, job in list(jobs.items()):
        if job["expires"] <= now:
            del jobs[key]
    for token, session in list(sessions.items()):
        if session["expires"] <= now:
            del sessions[token]
