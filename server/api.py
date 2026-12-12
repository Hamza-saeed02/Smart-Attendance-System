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


def _load_templates(conn):
    rows = conn.execute(
        "SELECT s.name, s.id, t.vector FROM templates t JOIN students s ON s.id = t.student_id"
    ).fetchall()
    if not rows:
        raise HTTPException(status_code=409, detail="no enrolled students")
    names = [r["name"] for r in rows]
    ids = {r["name"]: r["id"] for r in rows}
    vectors = np.array([np.frombuffer(r["vector"], dtype=np.float32) for r in rows])
    return names, ids, vectors


def _annotate(image, faces, results):
    canvas = image.copy()
    for face, (label, score) in zip(faces, results):
        x, y, w, h = [int(v) for v in face[:4]]
        colour = (34, 139, 34) if label != "unknown" else (60, 60, 200)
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
                "SELECT COUNT(DISTINCT student_id) FROM templates"
            ).fetchone()[0],
            "templates": conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0],
            "sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- students

@router.get("/students")
def list_students():
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT s.id, s.name, s.created_at, COUNT(t.id) AS templates "
            "FROM students s LEFT JOIN templates t ON t.student_id = s.id "
            "WHERE s.name NOT LIKE 'deleted_%' GROUP BY s.id ORDER BY s.name"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/students", status_code=201)
async def create_student(name: str = Form(...), files: List[UploadFile] = File(...)):
    conn = db.connect()
    recognizer = create_recognizer()
    try:
        clean = name.strip().lower().replace(" ", "_")
        if not clean:
            raise HTTPException(status_code=400, detail="name required")
        row = conn.execute("SELECT id FROM students WHERE name = ?", (clean,)).fetchone()
        if row:
            student_id = row["id"]
        else:
            student_id = conn.execute(
                "INSERT INTO students(name, created_at) VALUES (?, ?)", (clean, db.now())
            ).lastrowid

        added, rejected = 0, []
        for upload in files:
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

        if added == 0:
            conn.rollback()
            raise HTTPException(status_code=422, detail={"message": "no usable photos", "rejected": rejected})

        db.audit(conn, "student.enroll", f"{clean}: {added} templates")
        conn.commit()
        return {"id": student_id, "name": clean, "templates": added, "rejected": rejected}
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
            "SELECT c.*, (SELECT COUNT(*) FROM sessions s WHERE s.course_id = c.id) AS sessions "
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


@router.get("/sessions")
def list_sessions(course_id: Optional[int] = None):
    conn = db.connect()
    try:
        sql = (
            "SELECT s.*, c.code AS course_code, c.title AS course_title, "
            "(SELECT COUNT(*) FROM attendance a WHERE a.session_id = s.id) AS marks "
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


# ---------------------------------------------------------------- marking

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

        names, ids, vectors = _load_templates(conn)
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
    else:
        faces = detect_faces(images[0], score=0.85, min_size=20)
        if not faces:
            raise HTTPException(status_code=422, detail="no face found")
        face = max(faces, key=lambda item: item[2] * item[3])
        result = liveness_logic.check_lbp(images[0], face)

    result["file"] = files[0].filename
    result["strategy"] = strategy
    return result
