"""Mark attendance from a photo and export the register.

Rules implemented here:
  * one mark per student per course per session date (duplicates ignored)
  * faces below the threshold are never matched, they are reported as unknown
  * matches close to the threshold are marked but flagged for teacher review
  * every mark stores a timestamp, confidence and source image

Usage:
    python scripts/attendance.py --image dataset/test/2.jpeg --course "AI" --date 2026-12-11
    python scripts/attendance.py --export runs/attendance.csv
    python scripts/attendance.py --review --course "AI" --date 2026-12-11
"""

import argparse
import csv
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from common import ROOT, create_recognizer, detect_faces, embed_face, read_image

DB_PATH = ROOT / "attendance.db"
RUNS = ROOT / "runs"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}

ACCEPT = 0.48       # below this -> unknown
REVIEW_BAND = 0.07  # 0.48 .. 0.55 -> mark but flag for review

SCHEMA = """
CREATE TABLE IF NOT EXISTS attendance (
    id          INTEGER PRIMARY KEY,
    student_id  INTEGER NOT NULL REFERENCES students(id),
    course      TEXT NOT NULL,
    session     TEXT NOT NULL,
    marked_at   TEXT NOT NULL,
    confidence  REAL NOT NULL,
    status      TEXT NOT NULL,
    source      TEXT NOT NULL,
    UNIQUE(student_id, course, session)
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    return conn


def load_templates(conn):
    rows = conn.execute(
        "SELECT s.name, s.id, t.vector FROM templates t JOIN students s ON s.id = t.student_id"
    ).fetchall()
    if not rows:
        raise SystemExit("no templates - run scripts/enroll.py first")
    names = [r[0] for r in rows]
    ids = {r[0]: r[1] for r in rows}
    vectors = np.array([np.frombuffer(r[2], dtype=np.float32) for r in rows])
    return names, ids, vectors


def mark_photo(conn, path, course, session, recognizer, names, ids, vectors):
    image = read_image(path)
    faces = detect_faces(image, score=0.85, min_size=20)
    marked, duplicate, flagged, unknown = [], [], [], 0

    for face in faces:
        vector = embed_face(recognizer, image, face)
        sims = vectors @ vector
        best = int(np.argmax(sims))
        name, score = names[best], float(sims[best])

        if score < ACCEPT:
            unknown += 1
            continue

        status = "review" if score < ACCEPT + REVIEW_BAND else "ok"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            conn.execute(
                "INSERT INTO attendance(student_id, course, session, marked_at, confidence, status, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ids[name], course, session, now, round(score, 4), status, path.name),
            )
            marked.append((name, score, status))
            if status == "review":
                flagged.append((name, score))
        except sqlite3.IntegrityError:
            duplicate.append((name, score))

    return marked, duplicate, flagged, unknown, len(faces)


def export(conn, out_path):
    rows = conn.execute(
        "SELECT s.name, a.course, a.session, a.marked_at, a.confidence, a.status, a.source "
        "FROM attendance a JOIN students s ON s.id = a.student_id "
        "ORDER BY a.session, a.course, s.name"
    ).fetchall()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["student", "course", "session", "marked_at", "confidence", "status", "source"])
        writer.writerows(rows)
    return len(rows)


def review(conn, course, session):
    return conn.execute(
        "SELECT a.id, s.name, a.confidence, a.status FROM attendance a "
        "JOIN students s ON s.id = a.student_id "
        "WHERE a.course = ? AND a.session = ? ORDER BY a.status, s.name",
        (course, session),
    ).fetchall()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="photo to mark")
    parser.add_argument("--course", default="Artificial Intelligence")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"), help="session date")
    parser.add_argument("--export", help="write the register to this CSV")
    parser.add_argument("--review", action="store_true", help="list this session's marks")
    args = parser.parse_args()

    conn = connect()

    if args.image:
        names, ids, vectors = load_templates(conn)
        recognizer = create_recognizer()
        marked, duplicate, flagged, unknown, total = mark_photo(
            conn, Path(args.image), args.course, args.date, recognizer, names, ids, vectors
        )
        conn.commit()

        print(f"{Path(args.image).name}: {total} faces, {len(marked)} marked, "
              f"{len(duplicate)} already marked, {unknown} unknown")
        for name, score, status in marked:
            print(f"  present  {name:14} {score:.3f}  {status}")
        for name, score in duplicate:
            print(f"  repeat   {name:14} {score:.3f}  (ignored)")
        if flagged:
            print(f"  flagged for review: {', '.join(n for n, _ in flagged)}")

    if args.review:
        rows = review(conn, args.course, args.date)
        print(f"\nregister for {args.course} / {args.date}: {len(rows)} marks")
        for _, name, conf, status in rows:
            print(f"  {name:14} {conf:.3f}  {status}")

    if args.export:
        count = export(conn, Path(args.export))
        print(f"exported {count} marks -> {args.export}")

    conn.close()


if __name__ == "__main__":
    main()
