"""API routes. All recognition stays in scripts/, imported here."""

import base64
import csv
import sqlite3
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

import attendance as attendance_logic
import db
import recognize as recognize_logic
from common import ROOT, create_recognizer, detect_faces, embed_face

router = APIRouter(prefix="/api")
RUNS = ROOT / "runs"
ACCEPT = attendance_logic.ACCEPT
REVIEW_BAND = attendance_logic.REVIEW_BAND


# ---------------------------------------------------------------- helpers

def _decode(upload_bytes: bytes):
    array = np.frombuffer(upload_bytes, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="could not read image")
    return image


def _load_templates(conn, course_id):
    rows = conn.execute(
        "SELECT s.name, s.id, t.vector FROM templates t "
        "JOIN students s ON s.id = t.student_id "
        "JOIN course_students cs ON cs.student_id = s.id AND cs.course_id = ?",
        (course_id,),
    ).fetchall()
    if not rows:
        raise HTTPException(
            status_code=409,
            detail="no face photos enrolled in this course — add photos or mark attendance manually",
        )
    names = [r["name"] for r in rows]
    ids = {r["name"]: r["id"] for r in rows}
    vectors = np.array([np.frombuffer(r["vector"], dtype=np.float32) for r in rows])
    return names, ids, vectors


def _annotate(image, faces, results):
    canvas = image.copy()
    for face, (label, score) in zip(faces, results):
        x, y, w, h = [int(v) for v in face[:4]]
        colour = (34, 139, 34) if label not in ("unknown", "spoof") else (60, 60, 200)
        cv2.rectangle(canvas, (x, y), (x + w, y + h), colour, 3)
        text = f"{label} {score:.2f}"
        cv2.putText(canvas, text, (x, max(y - 10, 22)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)
    ok, buffer = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if not ok:
        return None
    return base64.b64encode(buffer.tobytes()).decode("ascii")


# ---------------------------------------------------------------- models

class CourseIn(BaseModel):
    code: str
    title: Optional[str] = None
    teacher: Optional[str] = None


class SessionIn(BaseModel):
    course_id: int
    date: str
    start_time: Optional[str] = None
    room: Optional[str] = None


class AttendancePatch(BaseModel):
    status: str


class ManualMarkIn(BaseModel):
    session_id: int
    student_id: int


# ---------------------------------------------------------------- health

@router.get("/health")
def health():
    conn = db.connect()
    try:
        return {
            "status": "ok",
            "students": conn.execute(
                "SELECT COUNT(*) FROM students WHERE name NOT LIKE 'deleted_%'"
            ).fetchone()[0],
            "templates": conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0],
            "sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            "rosters": conn.execute("SELECT COUNT(*) FROM course_students").fetchone()[0],
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- students

@router.get("/students")
def list_students(course_id: Optional[int] = None):
    conn = db.connect()
    try:
        sql = (
            "SELECT s.id, s.name, s.created_at, COUNT(DISTINCT t.id) AS templates, "
            "(SELECT GROUP_CONCAT(c.code, ',') FROM course_students cs "
            " JOIN courses c ON c.id = cs.course_id WHERE cs.student_id = s.id) AS course_codes, "
            "(SELECT GROUP_CONCAT(cs.course_id, ',') FROM course_students cs "
            " WHERE cs.student_id = s.id) AS course_ids "
            "FROM students s LEFT JOIN templates t ON t.student_id = s.id "
            "WHERE s.name NOT LIKE 'deleted_%'"
        )
        params = ()
        if course_id:
            sql += (
                " AND s.id IN (SELECT cs.student_id FROM course_students cs "
                "WHERE cs.course_id = ?)"
            )
            params = (course_id,)
        sql += " GROUP BY s.id ORDER BY s.name"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


@router.post("/students", status_code=201)
async def create_student(
    name: str = Form(...),
    course_id: Optional[int] = Form(None),
    files: Optional[List[UploadFile]] = File(None),
):
    conn = db.connect()
    try:
        clean = name.strip().lower().replace(" ", "_")
        if not clean:
            raise HTTPException(status_code=400, detail="name required")
        if course_id is not None:
            course = conn.execute(
                "SELECT id FROM courses WHERE id = ?", (course_id,)
            ).fetchone()
            if not course:
                raise HTTPException(status_code=404, detail="course not found")

        row = conn.execute("SELECT id FROM students WHERE name = ?", (clean,)).fetchone()
        if row:
            student_id = row["id"]
        else:
            student_id = conn.execute(
                "INSERT INTO students(name, created_at) VALUES (?, ?)", (clean, db.now())
            ).lastrowid

        uploads = list(files or [])
        recognizer = create_recognizer() if uploads else None
        added, rejected = 0, []
        for upload in uploads:
            image = _decode(await upload.read())
            faces = detect_faces(image, score=0.85, min_size=20)
            if not faces:
                rejected.append(f"{upload.filename}: no face")
                continue
            face = max(faces, key=lambda f: f[2] * f[3])
            if int(face[2]) < 60:
                rejected.append(f"{upload.filename}: face {int(face[2])}px too small")
                continue
            vector = embed_face(recognizer, image, face)
            conn.execute(
                "INSERT INTO templates(student_id, vector, source, face_width, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (student_id, vector.astype(np.float32).tobytes(), upload.filename,
                 int(face[2]), db.now()),
            )
            added += 1

        if added == 0 and course_id is None:
            conn.rollback()
            raise HTTPException(
                status_code=422,
                detail={"message": "no usable photos", "rejected": rejected},
            )

        if course_id is not None:
            conn.execute(
                "INSERT OR IGNORE INTO course_students(course_id, student_id, created_at) "
                "VALUES (?, ?, ?)",
                (course_id, student_id, db.now()),
            )

        scope = f"course={course_id}" if course_id is not None else "global"
        db.audit(conn, "student.enroll", f"{clean}: {added} templates {scope}")
        conn.commit()
        return {
            "id": student_id,
            "name": clean,
            "templates": added,
            "rejected": rejected,
            "course_id": course_id,
        }
    finally:
        conn.close()


@router.delete("/students/{student_id}")
def delete_student(student_id: int):
    conn = db.connect()
    try:
        row = conn.execute("SELECT name FROM students WHERE id = ?", (student_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="student not found")
        templates = conn.execute(
            "DELETE FROM templates WHERE student_id = ?", (student_id,)
        ).rowcount
        conn.execute("DELETE FROM course_students WHERE student_id = ?", (student_id,))
        conn.execute("UPDATE students SET name = ? WHERE id = ?", (f"deleted_{student_id}", student_id))
        db.audit(conn, "student.delete", f"id={student_id} templates={templates}")
        conn.commit()
        return {"deleted": student_id, "templates_removed": templates}
    finally:
        conn.close()


# ---------------------------------------------------------------- courses / sessions

@router.get("/courses")
def list_courses():
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT c.*, "
            "(SELECT COUNT(*) FROM sessions s WHERE s.course_id = c.id) AS sessions, "
            "(SELECT COUNT(*) FROM course_students cs WHERE cs.course_id = c.id) AS students "
            "FROM courses c ORDER BY c.code"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/courses", status_code=201)
def create_course(payload: CourseIn):
    conn = db.connect()
    try:
        course_id = db.ensure_course(conn, payload.code.strip().upper(), payload.title, payload.teacher)
        return {"id": course_id, "code": payload.code.upper()}
    finally:
        conn.close()


class RosterIn(BaseModel):
    student_id: int


@router.get("/courses/{course_id}/students")
def course_roster(course_id: int):
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT s.id, s.name, COUNT(t.id) AS templates "
            "FROM course_students cs JOIN students s ON s.id = cs.student_id "
            "LEFT JOIN templates t ON t.student_id = s.id "
            "WHERE cs.course_id = ? GROUP BY s.id ORDER BY s.name",
            (course_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/courses/{course_id}/students", status_code=201)
def add_to_course(course_id: int, payload: RosterIn):
    conn = db.connect()
    try:
        if not conn.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone():
            raise HTTPException(status_code=404, detail="course not found")
        if not conn.execute("SELECT id FROM students WHERE id = ?", (payload.student_id,)).fetchone():
            raise HTTPException(status_code=404, detail="student not found")
        conn.execute(
            "INSERT OR IGNORE INTO course_students(course_id, student_id, created_at) VALUES (?, ?, ?)",
            (course_id, payload.student_id, db.now()),
        )
        db.audit(conn, "roster.add", f"course={course_id} student={payload.student_id}")
        conn.commit()
        return {"course_id": course_id, "student_id": payload.student_id}
    finally:
        conn.close()


@router.delete("/courses/{course_id}/students/{student_id}")
def remove_from_course(course_id: int, student_id: int):
    conn = db.connect()
    try:
        removed = conn.execute(
            "DELETE FROM course_students WHERE course_id = ? AND student_id = ?",
            (course_id, student_id),
        ).rowcount
        if not removed:
            raise HTTPException(status_code=404, detail="student is not on this roster")
        db.audit(conn, "roster.remove", f"course={course_id} student={student_id}")
        conn.commit()
        return {"removed": removed}
    finally:
        conn.close()


@router.get("/sessions")
def list_sessions(course_id: Optional[int] = None):
    conn = db.connect()
    try:
        sql = (
            "SELECT s.*, c.code AS course_code, c.title AS course_title, "
            "(SELECT COUNT(*) FROM attendance a WHERE a.session_id = s.id) AS marks, "
            "(SELECT COUNT(*) FROM course_students cs WHERE cs.course_id = s.course_id) AS roster "
            "FROM sessions s JOIN courses c ON c.id = s.course_id"
        )
        params = ()
        if course_id:
            sql += " WHERE s.course_id = ?"
            params = (course_id,)
        sql += " ORDER BY s.date DESC, s.start_time"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


@router.post("/sessions", status_code=201)
def create_session(payload: SessionIn):
    conn = db.connect()
    try:
        session_id = db.ensure_session(conn, payload.course_id, payload.date, payload.start_time, payload.room)
        return {"id": session_id}
    finally:
        conn.close()


class RosterStateIn(BaseModel):
    state: str  # present | absent | clear


def _session_or_404(conn, session_id):
    session = conn.execute(
        "SELECT s.*, c.code, c.title AS course_title FROM sessions s "
        "JOIN courses c ON c.id = s.course_id WHERE s.id = ?",
        (session_id,),
    ).fetchone()
    if not session:
        raise HTTPException(status_code=404, detail="session not found")
    return session


@router.get("/sessions/{session_id}/roster")
def session_roster(session_id: int):
    conn = db.connect()
    try:
        session = _session_or_404(conn, session_id)
        rows = conn.execute(
            "SELECT s.id, s.name, "
            "(SELECT COUNT(*) FROM templates t WHERE t.student_id = s.id) AS templates, "
            "a.id AS mark_id, a.status, a.confidence, a.source, a.marked_at "
            "FROM course_students cs JOIN students s ON s.id = cs.student_id "
            "LEFT JOIN attendance a ON a.student_id = s.id AND a.session_id = ? "
            "WHERE cs.course_id = ? ORDER BY s.name",
            (session_id, session["course_id"]),
        ).fetchall()
        roster = []
        for row in rows:
            entry = dict(row)
            entry["state"] = "absent" if row["mark_id"] is None else row["status"]
            roster.append(entry)
        present = sum(1 for row in roster if row["state"] != "absent")
        return {
            "session_id": session_id,
            "course_id": session["course_id"],
            "course_code": session["code"],
            "course_title": session["course_title"],
            "date": session["date"],
            "start_time": session["start_time"],
            "roster": roster,
            "present": present,
            "absent": len(roster) - present,
        }
    finally:
        conn.close()


@router.put("/sessions/{session_id}/attendance/{student_id}")
def set_roster_state(session_id: int, student_id: int, payload: RosterStateIn):
    if payload.state not in {"present", "absent", "clear"}:
        raise HTTPException(status_code=400, detail="state must be present, absent or clear")
    conn = db.connect()
    try:
        session = _session_or_404(conn, session_id)
        enrolled = conn.execute(
            "SELECT 1 FROM course_students WHERE course_id = ? AND student_id = ?",
            (session["course_id"], student_id),
        ).fetchone()
        if not enrolled:
            raise HTTPException(status_code=400, detail="student is not on this course roster")

        existing = conn.execute(
            "SELECT id, status FROM attendance WHERE student_id = ? AND session_id = ?",
            (student_id, session_id),
        ).fetchone()

        if payload.state == "clear":
            if existing:
                conn.execute("DELETE FROM attendance WHERE id = ?", (existing["id"],))
        elif payload.state == "absent":
            if existing:
                conn.execute(
                    "UPDATE attendance SET status = 'absent', source = 'manual entry' WHERE id = ?",
                    (existing["id"],),
                )
            else:
                conn.execute(
                    "INSERT INTO attendance(student_id, course, session, marked_at, confidence, status, source, session_id) "
                    "VALUES (?, ?, ?, ?, 0.0, 'absent', 'manual entry', ?)",
                    (student_id, session["code"], session["date"], db.now(), session_id),
                )
        else:  # present
            if existing:
                if existing["status"] == "absent":
                    conn.execute(
                        "UPDATE attendance SET status = 'manual', confidence = 1.0, "
                        "source = 'manual entry', marked_at = ? WHERE id = ?",
                        (db.now(), existing["id"]),
                    )
            else:
                conn.execute(
                    "INSERT INTO attendance(student_id, course, session, marked_at, confidence, status, source, session_id) "
                    "VALUES (?, ?, ?, ?, 1.0, 'manual', 'manual entry', ?)",
                    (student_id, session["code"], session["date"], db.now(), session_id),
                )

        db.audit(
            conn, "attendance.set",
            f"session={session_id} student={student_id} state={payload.state}",
        )
        conn.commit()
        return {"session_id": session_id, "student_id": student_id, "state": payload.state}
    finally:
        conn.close()


@router.delete("/sessions/{session_id}/attendance")
def clear_session_marks(session_id: int):
    conn = db.connect()
    try:
        _session_or_404(conn, session_id)
        removed = conn.execute(
            "DELETE FROM attendance WHERE session_id = ?", (session_id,)
        ).rowcount
        db.audit(conn, "attendance.clear", f"session={session_id} removed={removed}")
        conn.commit()
        return {"session_id": session_id, "removed": removed}
    finally:
        conn.close()


@router.delete("/sessions/{session_id}")
def delete_session(session_id: int):
    conn = db.connect()
    try:
        _session_or_404(conn, session_id)
        marks = conn.execute(
            "DELETE FROM attendance WHERE session_id = ?", (session_id,)
        ).rowcount
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        db.audit(conn, "session.delete", f"session={session_id} marks={marks}")
        conn.commit()
        return {"deleted": session_id, "marks_removed": marks}
    finally:
        conn.close()


# ---------------------------------------------------------------- marking

_LIVE_STREAK = {}


@router.post("/live-frame")
async def live_frame(
    session_id: int = Form(...),
    file: UploadFile = File(...),
    check_liveness: bool = Form(True),
):
    """One live webcam frame: match roster faces and mark them present.

    Called repeatedly by the Mark page while the camera is on. Idempotent per
    session, so a student standing in front of the camera is marked once.

    Anti-spoof gate (default on): each recognised face must pass the photo
    liveness check (texture model + neural FAS when downloaded) in two
    consecutive frames before it is marked. Spoof verdicts are returned in
    `blocked` and never marked.
    """
    image = _decode(await file.read())
    conn = db.connect()
    try:
        session = conn.execute(
            "SELECT s.*, c.code FROM sessions s JOIN courses c ON c.id = s.course_id WHERE s.id = ?",
            (session_id,),
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="session not found")
        names, ids, vectors = _load_templates(conn, session["course_id"])
        recognizer = create_recognizer()
        faces = detect_faces(image, score=0.85, min_size=20)

        liveness_logic = None
        if check_liveness:
            try:
                import liveness as liveness_logic
            except ImportError:
                liveness_logic = None

        seen, marked, already, blocked, pending = [], [], [], [], []
        unknown, results = 0, []
        present_now = set()
        for face in faces:
            vector = embed_face(recognizer, image, face)
            sims = vectors @ vector
            best = int(np.argmax(sims))
            name, score = names[best], float(sims[best])
            if score < ACCEPT:
                unknown += 1
                results.append(("unknown", score))
                continue
            status = "review" if score < ACCEPT + REVIEW_BAND else "ok"
            entry = {"student": name, "confidence": round(score, 4), "status": status}

            if liveness_logic is not None:
                verdict = liveness_logic.check_photo(image, face)
                entry["liveness_score"] = verdict.get("score")
                entry["fas"] = verdict.get("fas")
                if verdict["verdict"] == "spoof":
                    _LIVE_STREAK.pop((session_id, name), None)
                    blocked.append({
                        **entry,
                        "suspected_source": verdict.get("suspected_source"),
                    })
                    results.append(("spoof", score))
                    continue
                if verdict["verdict"] != "live":
                    results.append(("spoof", score))
                    continue
                import time as _time

                now = _time.time()
                prev_count, prev_ts = _LIVE_STREAK.get((session_id, name), (0, 0.0))
                streak = (prev_count if now - prev_ts < 60 else 0) + 1
                _LIVE_STREAK[(session_id, name)] = (streak, now)
                if streak < 2:
                    pending.append(entry)
                    results.append((name, score))
                    continue

            seen.append(entry)
            present_now.add(name)
            results.append((name, score))
            try:
                conn.execute(
                    "INSERT INTO attendance(student_id, course, session, marked_at, confidence, status, source, session_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (ids[name], session["code"], session["date"], db.now(),
                     round(score, 4), status, "live camera", session_id),
                )
                marked.append(entry)
            except sqlite3.IntegrityError:
                already.append(entry)

        # Students who left the frame lose their streak.
        pending_names = {p["student"] for p in pending}
        for key in [k for k in _LIVE_STREAK if k[0] == session_id and k[1] not in present_now]:
            if key[1] not in pending_names:
                _LIVE_STREAK.pop(key, None)

        if marked:
            db.audit(conn, "attendance.live",
                     f"session={session_id} marked={[m['student'] for m in marked]} blocked={[b['student'] for b in blocked]}")
            conn.commit()
        return {
            "faces": len(faces),
            "seen": seen,
            "marked": marked,
            "already": already,
            "pending": pending,
            "blocked": blocked,
            "unknown": unknown,
            "liveness_checked": liveness_logic is not None,
            "annotated": _annotate(image, faces, results),
        }
    finally:
        conn.close()


@router.post("/mark")
async def mark(
    session_id: int = Form(...),
    file: Optional[UploadFile] = File(None),
    files: List[UploadFile] = File(default=[]),
):
    # `file` keeps the single-photo API/CLI contract; the UI posts `files`.
    uploads = ([file] if file is not None else []) + list(files or [])
    if not uploads:
        raise HTTPException(status_code=422, detail="no photo uploaded")

    conn = db.connect()
    try:
        session = conn.execute(
            "SELECT s.*, c.code FROM sessions s JOIN courses c ON c.id = s.course_id WHERE s.id = ?",
            (session_id,),
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="session not found")

        names, ids, vectors = _load_templates(conn, session["course_id"])
        recognizer = create_recognizer()

        marked, duplicates = [], []
        unknown_total, faces_total = 0, 0
        photos = []

        for upload in uploads:
            image = _decode(await upload.read())
            faces = detect_faces(image, score=0.85, min_size=20)
            faces_total += len(faces)

            photo_marked, photo_duplicates = [], []
            unknown, results = 0, []
            for face in faces:
                vector = embed_face(recognizer, image, face)
                sims = vectors @ vector
                best = int(np.argmax(sims))
                name, score = names[best], float(sims[best])
                if score < ACCEPT:
                    unknown += 1
                    results.append(("unknown", score))
                    continue

                status = "review" if score < ACCEPT + REVIEW_BAND else "ok"
                results.append((name, score))
                row = {"student": name, "confidence": round(score, 4), "photo": upload.filename}
                try:
                    conn.execute(
                        "INSERT INTO attendance(student_id, course, session, marked_at, confidence, status, source, session_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (ids[name], session["code"], session["date"], db.now(), round(score, 4),
                         status, upload.filename, session_id),
                    )
                    marked.append({**row, "status": status})
                    photo_marked.append({**row, "status": status})
                except sqlite3.IntegrityError:
                    duplicates.append(row)
                    photo_duplicates.append(row)

            unknown_total += unknown
            photos.append({
                "name": upload.filename,
                "faces": len(faces),
                "marked": photo_marked,
                "duplicates": photo_duplicates,
                "unknown": unknown,
                "annotated": _annotate(image, faces, results),
            })

        db.audit(
            conn, "attendance.mark",
            f"session={session_id} photos={len(uploads)} marked={len(marked)} unknown={unknown_total}",
        )
        conn.commit()

        return {
            "faces": faces_total,
            "marked": marked,
            "duplicates": duplicates,
            "unknown": unknown_total,
            "photos": photos,
            # Most recent annotated frame; the UI can show any entry in `photos`.
            "annotated": photos[-1]["annotated"],
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- register

@router.get("/attendance")
def get_attendance(session_id: Optional[int] = None, course: Optional[str] = None):
    conn = db.connect()
    try:
        sql = (
            "SELECT a.id, s.name AS student, a.course, a.session, a.marked_at, a.confidence, "
            "a.status, a.source, a.session_id FROM attendance a JOIN students s ON s.id = a.student_id"
        )
        clauses, params = [], []
        if session_id:
            clauses.append("a.session_id = ?")
            params.append(session_id)
        if course:
            clauses.append("a.course = ?")
            params.append(course)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY a.session DESC, s.name"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


@router.post("/attendance/manual", status_code=201)
def manual_mark(payload: ManualMarkIn):
    """Teacher override: mark a student present without a face match."""
    conn = db.connect()
    try:
        session = conn.execute(
            "SELECT s.*, c.code FROM sessions s JOIN courses c ON c.id = s.course_id WHERE s.id = ?",
            (payload.session_id,),
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="session not found")
        student = conn.execute(
            "SELECT name FROM students WHERE id = ?", (payload.student_id,)
        ).fetchone()
        if not student:
            raise HTTPException(status_code=404, detail="student not found")
        enrolled = conn.execute(
            "SELECT 1 FROM course_students WHERE course_id = ? AND student_id = ?",
            (session["course_id"], payload.student_id),
        ).fetchone()
        if not enrolled:
            raise HTTPException(status_code=400, detail="student is not on this course roster")
        try:
            mark_id = conn.execute(
                "INSERT INTO attendance(student_id, course, session, marked_at, confidence, status, source, session_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (payload.student_id, session["code"], session["date"], db.now(), 1.0,
                 "manual", "manual entry", payload.session_id),
            ).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="student already marked for this session")
        db.audit(conn, "attendance.manual", f"session={payload.session_id} student={payload.student_id}")
        conn.commit()
        return {"id": mark_id, "student": student["name"], "status": "manual"}
    finally:
        conn.close()


@router.patch("/attendance/{mark_id}")
def patch_attendance(mark_id: int, payload: AttendancePatch):
    if payload.status not in {"ok", "review", "manual", "absent"}:
        raise HTTPException(status_code=400, detail="invalid status")
    conn = db.connect()
    try:
        changed = conn.execute(
            "UPDATE attendance SET status = ? WHERE id = ?", (payload.status, mark_id)
        ).rowcount
        if not changed:
            raise HTTPException(status_code=404, detail="mark not found")
        db.audit(conn, "attendance.review", f"mark={mark_id} status={payload.status}")
        conn.commit()
        return {"id": mark_id, "status": payload.status}
    finally:
        conn.close()


@router.get("/attendance.csv", response_class=PlainTextResponse)
def attendance_csv(session_id: Optional[int] = None):
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT s.name, a.course, a.session, a.marked_at, a.confidence, a.status, a.source "
            "FROM attendance a JOIN students s ON s.id = a.student_id "
            + ("WHERE a.session_id = ? " if session_id else "")
            + "ORDER BY a.session DESC, s.name",
            (session_id,) if session_id else (),
        ).fetchall()
        import io

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["student", "course", "session", "marked_at", "confidence", "status", "source"])
        writer.writerows([tuple(r) for r in rows])
        return PlainTextResponse(
            buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=attendance.csv"},
        )
    finally:
        conn.close()


# ---------------------------------------------------------------- metrics

@router.get("/metrics")
def metrics():
    curve = []
    path = RUNS / "calibration.csv"
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            curve = [
                {"threshold": float(r["threshold"]), "FAR": float(r["FAR"]),
                 "FRR": float(r["FRR"]), "TAR": float(r["TAR"])}
                for r in csv.DictReader(fh)
            ]
    genuine = impostor = 0
    pairs = RUNS / "pairs.csv"
    if pairs.exists():
        with pairs.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row["pair"] == "genuine":
                    genuine += 1
                else:
                    impostor += 1

    best = min(curve, key=lambda r: abs(r["FAR"] - r["FRR"])) if curve else None
    return {
        "curve": curve,
        "eer": round((best["FAR"] + best["FRR"]) / 2, 4) if best else None,
        "eer_threshold": best["threshold"] if best else None,
        "genuine_pairs": genuine,
        "impostor_pairs": impostor,
        "figures": {
            name: f"/api/figures/{name}"
            for name in ("roc.png", "det.png", "scores.png")
            if (RUNS / name).exists()
        },
    }


@router.get("/figures/{name}")
def figure(name: str):
    from fastapi.responses import FileResponse

    allowed = {"roc.png", "det.png", "scores.png"}
    if name not in allowed:
        raise HTTPException(status_code=404, detail="unknown figure")
    path = RUNS / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="run scripts/plot_metrics.py first")
    return FileResponse(str(path), media_type="image/png")


# ---------------------------------------------------------------- liveness

@router.post("/liveness")
async def liveness(strategy: str = Form("lbp"), files: List[UploadFile] = File(...)):
    """Score liveness with the passive LBP check or the active blink burst."""
    try:
        import liveness as liveness_logic
    except ImportError:
        raise HTTPException(status_code=501, detail="liveness module not installed")

    if strategy not in {"lbp", "blink"}:
        raise HTTPException(status_code=400, detail="strategy must be lbp or blink")
    if not files:
        raise HTTPException(status_code=422, detail="no image uploaded")

    images = [_decode(await upload.read()) for upload in files]
    if strategy == "blink":
        result = liveness_logic.check_blink(images)
        result["file"] = files[0].filename
        result["strategy"] = strategy
        return result

    # Passive single-photo check: every face in the photo, real vs
    # printed photo / phone screen.
    result = liveness_logic.check_photo_all(images[0])
    if result["verdict"] == "unknown":
        raise HTTPException(status_code=422, detail="no face found")
    result["file"] = files[0].filename
    return result
