"""Smoke test for the FastAPI backend.

Runs against a live server on 127.0.0.1:8000:

    python -m uvicorn server.app:app --port 8000
    python scripts/smoke_api.py
"""

import json
import os
import sys
import urllib.request
import uuid
from datetime import datetime

BASE = "http://127.0.0.1:8000"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def post_json(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        BASE + path, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    return json.loads(urllib.request.urlopen(req).read())


def post_file(path, fields, filefield, filepath):
    boundary = uuid.uuid4().hex
    body = b""
    for key, value in fields.items():
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
        ).encode()
    with open(filepath, "rb") as handle:
        content = handle.read()
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{filefield}"; '
        f'filename="{os.path.basename(filepath)}"\r\nContent-Type: image/jpeg\r\n\r\n'
    ).encode() + content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        BASE + path,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    return json.loads(urllib.request.urlopen(req).read())


def main():
    failures = []

    def check(name, condition, detail=""):
        print(("PASS " if condition else "FAIL ") + name + (" :: " + str(detail) if detail else ""))
        if not condition:
            failures.append(name)

    health = json.loads(urllib.request.urlopen(BASE + "/api/health").read())
    check("health", health["status"] == "ok" and health["templates"] == 34, health)

    session = post_json(
        "/api/sessions",
        {
            "course_id": 1,
            "date": "2026-12-12",
            # Unique start time keeps the smoke test repeatable: each run gets a
            # fresh register, so "marked == 5" stays a real assertion.
            "start_time": datetime.now().strftime("%H:%M:%S"),
            "room": "Lab 3",
        },
    )
    session_id = session["id"]

    group = os.path.join(ROOT, "dataset", "test", "IMG-20261210-WA0015.jpg")
    first = post_file("/api/mark", {"session_id": session_id}, "file", group)
    check(
        "mark group photo",
        first["faces"] >= 5 and len(first["marked"]) == 5,
        f"faces={first['faces']} marked={len(first['marked'])} unknown={first['unknown']}",
    )
    check("annotated image returned", bool(first["annotated"]), len(first["annotated"] or ""))

    second = post_file("/api/mark", {"session_id": session_id}, "file", group)
    check(
        "re-mark is idempotent",
        len(second["marked"]) == 0 and len(second["duplicates"]) == 5,
        f"marked={len(second['marked'])} duplicates={len(second['duplicates'])}",
    )

    strangers = os.path.join(ROOT, "dataset", "test", "IMG-20261210-WA0034.jpg")
    third = post_file("/api/mark", {"session_id": session_id}, "file", strangers)
    check(
        "unknown photo rejected",
        third["unknown"] > 0 and len(third["marked"]) == 0,
        f"faces={third['faces']} marked={len(third['marked'])} unknown={third['unknown']}",
    )

    csv_body = urllib.request.urlopen(
        f"{BASE}/api/attendance.csv?session_id={session_id}"
    ).read().decode()
    header = csv_body.splitlines()[0]
    check(
        "csv export",
        header == "student,course,session,marked_at,confidence,status,source",
        header,
    )

    metrics = json.loads(urllib.request.urlopen(BASE + "/api/metrics").read())
    check(
        "metrics curve",
        len(metrics["curve"]) > 10 and metrics["eer"] == 0.0,
        f"rows={len(metrics['curve'])} eer={metrics['eer']}",
    )

    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
