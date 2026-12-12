"""Smoke test for the FastAPI backend.

Runs against a live server on 127.0.0.1:8000:

    python -m uvicorn server.app:app --port 8000
    python scripts/smoke_api.py
"""

import json
import os
import sqlite3
import sys
import urllib.error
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


def get_json(path):
    return json.loads(urllib.request.urlopen(BASE + path).read())


def put_json(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        BASE + path, data=data, headers={"Content-Type": "application/json"}, method="PUT"
    )
    return json.loads(urllib.request.urlopen(req).read())


def delete_json(path):
    req = urllib.request.Request(BASE + path, method="DELETE")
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


def post_files(path, fields, filefield, filepaths):
    boundary = uuid.uuid4().hex
    body = b""
    for key, value in fields.items():
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
        ).encode()
    for filepath in filepaths:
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
    baseline_templates = health["templates"]
    check("health", health["status"] == "ok" and baseline_templates > 0, health)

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

    group_two = os.path.join(ROOT, "dataset", "test", "IMG-20261210-WA0020.jpg")
    multi_session = post_json(
        "/api/sessions",
        {"course_id": 1, "date": "2026-12-12",
         "start_time": datetime.now().strftime("%H:%M:%S") + "u", "room": "Lab 3"},
    )
    multi = post_files(
        "/api/mark", {"session_id": multi_session["id"]}, "files", [group, group_two]
    )
    check(
        "multi-photo mark",
        multi["faces"] == 9
        and len(multi["marked"]) == 5
        and len(multi["duplicates"]) == 4
        and len(multi["photos"]) == 2,
        f"faces={multi['faces']} marked={len(multi['marked'])} "
        f"duplicates={len(multi['duplicates'])} photos={len(multi['photos'])}",
    )
    check(
        "annotated image per photo",
        all(len(photo["annotated"]) > 1000 for photo in multi["photos"]),
        [len(photo["annotated"]) for photo in multi["photos"]],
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

    passive = post_file("/api/liveness", {"strategy": "lbp"}, "files", group)
    check(
        "liveness passive on real photo",
        passive["verdict"] == "live" and 0 < passive["score"] <= 1,
        f"verdict={passive['verdict']} score={passive['score']}",
    )

    replay = post_files(
        "/api/liveness", {"strategy": "blink"}, "files", [group, group, group, group, group, group]
    )
    check(
        "liveness blink on frozen replay",
        replay["verdict"] == "spoof",
        f"verdict={replay['verdict']} score={replay['score']} frames={replay['frames']}",
    )

    enrolled = post_file("/api/students", {"name": "smoke_delete"}, "files", group)
    check(
        "enroll rollback student",
        enrolled["templates"] >= 1,
        f"templates={enrolled['templates']} rejected={enrolled['rejected']}",
    )
    req = urllib.request.Request(
        f"{BASE}/api/students/{enrolled['id']}", method="DELETE"
    )
    removed = json.loads(urllib.request.urlopen(req).read())
    check(
        "delete removes templates only",
        removed["templates_removed"] == enrolled["templates"],
        removed,
    )
    after = json.loads(urllib.request.urlopen(BASE + "/api/health").read())
    check("template count restored", after["templates"] == baseline_templates, after["templates"])

    manual_session = post_json(
        "/api/sessions",
        {"course_id": 1, "date": "2026-12-12",
         "start_time": datetime.now().strftime("%H:%M:%S") + "m", "room": "Lab 3"},
    )

    courses = get_json("/api/courses")
    check(
        "courses expose roster sizes",
        all("students" in course for course in courses)
        and any(course["code"] == "AI" and course["students"] == 5 for course in courses),
        [(course["code"], course["students"]) for course in courses],
    )
    course_roster = get_json("/api/courses/1/students")
    check("course roster endpoint", len(course_roster) == 5, len(course_roster))

    register = get_json(f"/api/sessions/{manual_session['id']}/roster")
    check(
        "session roster starts all absent",
        register["course_code"] == "AI"
        and len(register["roster"]) == 5
        and register["present"] == 0,
        f"{register['present']} present / {len(register['roster'])} rows",
    )
    put_json(f"/api/sessions/{manual_session['id']}/attendance/1", {"state": "present"})
    register = get_json(f"/api/sessions/{manual_session['id']}/roster")
    check(
        "roster present toggle",
        register["present"] == 1
        and next(row for row in register["roster"] if row["id"] == 1)["state"] == "manual",
        f"{register['present']} present",
    )
    put_json(f"/api/sessions/{manual_session['id']}/attendance/1", {"state": "clear"})
    register = get_json(f"/api/sessions/{manual_session['id']}/roster")
    check("roster clear toggle", register["present"] == 0, f"{register['present']} present")

    manual = post_json(
        "/api/attendance/manual",
        {"session_id": manual_session["id"], "student_id": 1},
    )
    check("manual mark", manual["status"] == "manual", manual)

    try:
        post_json(
            "/api/attendance/manual",
            {"session_id": manual_session["id"], "student_id": 1},
        )
        duplicate_manual = False
    except urllib.error.HTTPError as error:
        duplicate_manual = error.code == 409
    check("manual duplicate rejected", duplicate_manual)

    cleared = delete_json(f"/api/sessions/{manual_session['id']}/attendance")
    check("clear session entries", cleared["removed"] == 1, cleared)

    live_session = post_json(
        "/api/sessions",
        {"course_id": 1, "date": "2026-12-12",
         "start_time": datetime.now().strftime("%H:%M:%S") + "v", "room": "Lab 3"},
    )
    live_fields = {"session_id": live_session["id"], "check_liveness": "true"}
    frame1 = post_file("/api/live-frame", live_fields, "file", group)
    check(
        "live frame 1 pending (anti-spoof)",
        len(frame1["marked"]) == 0 and len(frame1["pending"]) == 5 and len(frame1["blocked"]) == 0,
        f"marked={len(frame1['marked'])} pending={len(frame1['pending'])} blocked={len(frame1['blocked'])}",
    )
    frame2 = post_file("/api/live-frame", live_fields, "file", group)
    check("live frame 2 marks", len(frame2["marked"]) == 5, f"marked={len(frame2['marked'])}")

    # Physical attack sample (CASIA-FASD printed-photo capture in liveness_data/).
    # The live-frame gate only applies to recognised enrolled faces, so the
    # blocking check runs through the photo liveness endpoint instead. The old
    # synthetic print proxy is a digital degradation with no physical artifact
    # and is no longer used as the blocking case.
    casia_print_dir = os.path.join(ROOT, "liveness_data", "print")
    casia_samples = sorted(
        f for f in os.listdir(casia_print_dir) if f.endswith(".jpg")
    ) if os.path.isdir(casia_print_dir) else []
    if casia_samples:
        casia_verdict = post_file(
            "/api/liveness", {"strategy": "lbp"}, "files",
            os.path.join(casia_print_dir, casia_samples[0]),
        )
        check(
            "photo check blocks physical print (CASIA)",
            casia_verdict["verdict"] == "spoof",
            f"verdict={casia_verdict['verdict']} score={casia_verdict['score']}",
        )
    else:
        print("SKIP photo check blocks physical print (CASIA) :: liveness_data/print missing")

    # Keep the demo database tidy: remove the two registers this run created.
    # Attendance rows go first (no ON DELETE CASCADE by design).
    conn = sqlite3.connect(os.path.join(ROOT, "attendance.db"))
    for test_session in (
        session_id, manual_session["id"], multi_session["id"],
        live_session["id"],
    ):
        conn.execute("DELETE FROM attendance WHERE session_id = ?", (test_session,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (test_session,))
    conn.execute(
        "DELETE FROM students WHERE name LIKE 'deleted_%' "
        "AND id NOT IN (SELECT student_id FROM templates)"
    )
    conn.commit()
    conn.close()
    print("cleaned up smoke-test sessions")

    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
