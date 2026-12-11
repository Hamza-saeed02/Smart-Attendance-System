"""Enroll students: turn face photos into stored face templates.

"Enrollment" is the one-time step that converts each student's photos into a
numeric fingerprint (an embedding). No training happens here - the SFace model
is already trained. We simply run every photo through it and save the resulting
128-number vectors in a database.

    dataset/<student>/*.jpg  ->  attendance.db  (templates)

At recognition time the same model produces a new vector for each face in the
camera frame, and we compare it against the stored ones.

Usage:
    python scripts/enroll.py
    python scripts/enroll.py --rebuild
"""

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from common import (
    DATASET_ROOT,
    ROOT,
    create_recognizer,
    detect_faces,
    embed_face,
    read_image,
)

DB_PATH = ROOT / "attendance.db"
SKIP = {"test", "_crops", "_clusters", "_duplicates"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
MIN_FACE = 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id     INTEGER PRIMARY KEY,
    name   TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS templates (
    id         INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    vector     BLOB NOT NULL,
    source     TEXT NOT NULL,
    face_width INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def open_db(rebuild: bool):
    if rebuild and DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    return conn


def student_dirs():
    if not DATASET_ROOT.exists():
        raise SystemExit(f"missing dataset folder: {DATASET_ROOT}")
    return sorted(
        p
        for p in DATASET_ROOT.iterdir()
        if p.is_dir() and p.name not in SKIP and not p.name.startswith(("_", "."))
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild", action="store_true", help="delete and recreate attendance.db")
    parser.add_argument("--min-face", type=int, default=MIN_FACE)
    args = parser.parse_args()

    conn = open_db(args.rebuild)
    recognizer = create_recognizer()
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        ("model", "sface_2021dec / yunet_2023mar"),
    )
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        ("created_at", datetime.now(timezone.utc).isoformat()),
    )

    total_templates = 0
    rows = []

    for person_dir in student_dirs():
        name = person_dir.name
        cursor = conn.execute("SELECT id FROM students WHERE name = ?", (name,))
        existing = cursor.fetchone()
        if existing:
            student_id = existing[0]
        else:
            student_id = conn.execute(
                "INSERT INTO students(name) VALUES (?)", (name,)
            ).lastrowid

        images = sorted(f for f in person_dir.iterdir() if f.suffix.lower() in IMAGE_SUFFIXES)
        added, skipped = 0, []

        for image_path in images:
            image = read_image(image_path)
            faces = detect_faces(image, score=0.85, min_size=20)
            if not faces:
                skipped.append(f"{image_path.name} (no face)")
                continue
            face = max(faces, key=lambda f: f[2] * f[3])
            if int(face[2]) < args.min_face:
                skipped.append(f"{image_path.name} (face {int(face[2])}px < {args.min_face})")
                continue
            if len(faces) > 1:
                skipped.append(f"{image_path.name} ({len(faces)} faces, kept largest)")

            vector = embed_face(recognizer, image, face)
            conn.execute(
                "INSERT INTO templates(student_id, vector, source, face_width, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    student_id,
                    vector.astype(np.float32).tobytes(),
                    str(image_path.relative_to(ROOT)),
                    int(face[2]),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            added += 1

        conn.commit()
        total_templates += added
        rows.append((name, len(images), added, skipped))

    width = max(len(r[0]) for r in rows) if rows else 10
    print(f"{'student':{width}} {'photos':>7} {'templates':>10}")
    print("-" * (width + 20))
    for name, photos, added, skipped in rows:
        print(f"{name:{width}} {photos:>7} {added:>10}")
        for note in skipped:
            print(f"{'':{width}}   note: {note}")

    print(f"\n{len(rows)} students, {total_templates} templates -> {DB_PATH}")
    conn.close()


if __name__ == "__main__":
    sys.exit(main())
