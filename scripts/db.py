"""Database schema and helpers shared by the CLI scripts and the API."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "attendance.db"

# Seeded on init so a fresh install has the courses used in the demo.
DEFAULT_COURSES = [
    ("AI", "Artificial Intelligence"),
    ("DAA", "Design and Analysis of Algorithms"),
    ("OS", "Operating Systems"),
    ("CA", "Computer Architecture"),
    ("TA", "Theory of Automata"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id         INTEGER PRIMARY KEY,
    name       TEXT UNIQUE NOT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS templates (
    id         INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    vector     BLOB NOT NULL,
    source     TEXT NOT NULL,
    face_width INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
    id         INTEGER PRIMARY KEY,
    code       TEXT UNIQUE NOT NULL,
    title      TEXT,
    teacher    TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id         INTEGER PRIMARY KEY,
    course_id  INTEGER NOT NULL REFERENCES courses(id),
    date       TEXT NOT NULL,
    start_time TEXT,
    room       TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(course_id, date, start_time)
);

CREATE TABLE IF NOT EXISTS course_students (
    course_id  INTEGER NOT NULL REFERENCES courses(id),
    student_id INTEGER NOT NULL REFERENCES students(id),
    created_at TEXT NOT NULL,
    PRIMARY KEY (course_id, student_id)
);

CREATE TABLE IF NOT EXISTS attendance (
    id          INTEGER PRIMARY KEY,
    student_id  INTEGER NOT NULL REFERENCES students(id),
    course      TEXT NOT NULL,
    session     TEXT NOT NULL,
    marked_at   TEXT NOT NULL,
    confidence  REAL NOT NULL,
    status      TEXT NOT NULL,
    source      TEXT NOT NULL,
    session_id  INTEGER REFERENCES sessions(id),
    UNIQUE(student_id, session_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id        INTEGER PRIMARY KEY,
    at        TEXT NOT NULL,
    actor     TEXT NOT NULL,
    action    TEXT NOT NULL,
    detail    TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def audit(conn, action, detail="", actor="system"):
    conn.execute(
        "INSERT INTO audit_log(at, actor, action, detail) VALUES (?, ?, ?, ?)",
        (now(), actor, action, detail),
    )


def _column_exists(conn, table, column):
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(row[1] == column for row in rows)


def _migrate_attendance_key(conn):
    """v2 keyed marks by (student, course, date). Two sessions on one day collided.

    Rebuild the table so a student can be marked once per session instead.
    """
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'attendance'"
    ).fetchone()
    definition = (row["sql"] or "") if row else ""
    if "UNIQUE(student_id, session_id)" in definition.replace("\n", " "):
        return

    conn.execute(
        "DELETE FROM attendance WHERE session_id IS NOT NULL AND id NOT IN ("
        "SELECT MIN(id) FROM attendance WHERE session_id IS NOT NULL "
        "GROUP BY student_id, session_id)"
    )
    conn.executescript(
        """
        CREATE TABLE attendance_new (
            id          INTEGER PRIMARY KEY,
            student_id  INTEGER NOT NULL REFERENCES students(id),
            course      TEXT NOT NULL,
            session     TEXT NOT NULL,
            marked_at   TEXT NOT NULL,
            confidence  REAL NOT NULL,
            status      TEXT NOT NULL,
            source      TEXT NOT NULL,
            session_id  INTEGER REFERENCES sessions(id),
            UNIQUE(student_id, session_id)
        );
        INSERT INTO attendance_new
            (id, student_id, course, session, marked_at, confidence, status, source, session_id)
            SELECT id, student_id, course, session, marked_at, confidence, status, source, session_id
            FROM attendance;
        DROP TABLE attendance;
        ALTER TABLE attendance_new RENAME TO attendance;
        """
    )
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', '3')")


def init(path=DB_PATH, seed=True):
    """Create or upgrade the schema. Safe to run repeatedly."""
    conn = connect(path)
    conn.executescript(SCHEMA)

    if not _column_exists(conn, "attendance", "session_id"):
        conn.execute("ALTER TABLE attendance ADD COLUMN session_id INTEGER REFERENCES sessions(id)")
    if not _column_exists(conn, "students", "created_at"):
        conn.execute("ALTER TABLE students ADD COLUMN created_at TEXT")

    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', '4')"
    )

    if seed:
        for code, title in DEFAULT_COURSES:
            ensure_course(conn, code, title, "Course Instructor")

    # Backfill courses/sessions for attendance rows created before P0.
    rows = conn.execute(
        "SELECT DISTINCT course, session FROM attendance WHERE session_id IS NULL"
    ).fetchall()
    for row in rows:
        course_id = ensure_course(conn, row["course"])
        session_id = ensure_session(conn, course_id, row["session"])
        conn.execute(
            "UPDATE attendance SET session_id = ? WHERE course = ? AND session = ?",
            (session_id, row["course"], row["session"]),
        )

    _migrate_attendance_key(conn)

    # Schema v4: recognition is scoped to a course roster. Seed an empty roster
    # from legacy data - every existing student in AI (their only course), plus
    # anyone who has attendance in another course.
    roster_size = conn.execute("SELECT COUNT(*) FROM course_students").fetchone()[0]
    if roster_size == 0:
        ai = conn.execute("SELECT id FROM courses WHERE code = 'AI'").fetchone()
        if ai:
            conn.execute(
                "INSERT OR IGNORE INTO course_students(course_id, student_id, created_at) "
                "SELECT ?, id, ? FROM students WHERE name NOT LIKE 'deleted_%'",
                (ai["id"], now()),
            )
        conn.execute(
            "INSERT OR IGNORE INTO course_students(course_id, student_id, created_at) "
            "SELECT s.course_id, a.student_id, ? FROM attendance a "
            "JOIN sessions s ON s.id = a.session_id",
            (now(),),
        )

    conn.commit()
    conn.close()


def ensure_course(conn, code, title=None, teacher=None):
    row = conn.execute("SELECT id FROM courses WHERE code = ?", (code,)).fetchone()
    if row:
        return row["id"]
    cursor = conn.execute(
        "INSERT INTO courses(code, title, teacher, created_at) VALUES (?, ?, ?, ?)",
        (code, title or code, teacher, now()),
    )
    conn.commit()
    return cursor.lastrowid


def ensure_session(conn, course_id, date, start_time=None, room=None):
    row = conn.execute(
        "SELECT id FROM sessions WHERE course_id = ? AND date = ? AND "
        "COALESCE(start_time, '') = COALESCE(?, '')",
        (course_id, date, start_time),
    ).fetchone()
    if row:
        return row["id"]
    cursor = conn.execute(
        "INSERT INTO sessions(course_id, date, start_time, room, created_at) VALUES (?, ?, ?, ?, ?)",
        (course_id, date, start_time, room, now()),
    )
    conn.commit()
    return cursor.lastrowid


def resolve_session(conn, course_code, date):
    """Course code + date -> (course_id, session_id), creating rows as needed."""
    course_id = ensure_course(conn, course_code)
    session_id = ensure_session(conn, course_id, date)
    return course_id, session_id


if __name__ == "__main__":
    init()
    print(f"schema ready: {DB_PATH}")
