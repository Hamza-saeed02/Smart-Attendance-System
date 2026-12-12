"""Print the live database schema and row counts (audit / report evidence)."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from db import DB_PATH  # noqa: E402

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

print(f"database: {DB_PATH}\n")
for table in (
    "students", "templates", "courses", "course_students", "sessions",
    "attendance", "audit_log", "meta",
):
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    if not row:
        continue
    count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"{table} ({count} rows)")
    for line in (row["sql"] or "").splitlines():
        print("  " + line)
    print()

print("sessions:")
for row in conn.execute(
    "SELECT s.id, c.code, s.date, s.start_time, "
    "(SELECT COUNT(*) FROM attendance a WHERE a.session_id = s.id) AS marks "
    "FROM sessions s JOIN courses c ON c.id = s.course_id ORDER BY s.id"
):
    print(f"  #{row['id']} {row['code']} {row['date']} {row['start_time'] or '-'} marks={row['marks']}")
