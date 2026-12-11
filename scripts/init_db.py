"""Create or upgrade attendance.db, then report what is inside.

Usage:
    python scripts/init_db.py
    python scripts/init_db.py --fresh
"""

import argparse
import sys

from db import DB_PATH, connect, init


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="delete the database first")
    args = parser.parse_args()

    if args.fresh and DB_PATH.exists():
        DB_PATH.unlink()

    init()

    conn = connect()
    counts = {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("students", "templates", "courses", "sessions", "attendance", "audit_log")
    }
    conn.close()

    print(f"database: {DB_PATH}")
    for table, count in counts.items():
        print(f"  {table:12} {count:>5}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
