# PROGRESS

Append-only log. Newest entries at the bottom.

## 2026-12-12 — P0 schema: courses, sessions, audit log

- Files: `scripts/db.py` (new), `scripts/init_db.py` (new), `scripts/attendance.py`,
  `scripts/enroll.py`.
- What changed: courses/sessions/audit_log tables, `attendance.session_id`,
  `scripts/init_db.py --fresh`, idempotent enrollment (skip already-enrolled source).
- Verified: `python scripts/init_db.py --fresh` -> 0 students; `python scripts/enroll.py`
  -> 5 students / 34 templates; legacy 5 attendance rows backfilled to course AI
  session 2026-12-11 (`sessions 1`, `attendance 5` after restore).
- Commit: `c975062`.

## 2026-12-12 — P1 FastAPI backend

- Files: `server/__init__.py`, `server/app.py`, `server/api.py`, `scripts/smoke_api.py`.
- Routes: health, students (list/create/delete), courses, sessions, mark, attendance
  (list/patch/csv), metrics, figures, liveness (501 until P3).
- Verified: `python scripts/smoke_api.py` ->
  health ok 34 templates; mark group photo faces=5 marked=5; re-mark duplicates=5;
  unknown photo faces=12 marked=0 unknown=8; CSV header correct; metrics 48 rows, EER 0.0.
- Next: P2 React UI.
## 2026-12-12 — P2 React UI (Vite + Tailwind) + schema fix

- Files: `web/` (Vite app), `server/app.py` (SPA fallback + /assets mount),
  `server/api.py` (manual mark route), `scripts/db_info.py`, `scripts/smoke_ui.py`.
- Pages: Dashboard, Mark, Review, Students, Sessions, Liveness, Evaluation.
- Schema fix: attendance is now UNIQUE(student_id, session_id); the old
  (student, course, date) key collided for two sessions on the same day.
  Verified two sessions on 2026-12-12 can each mark the same 5 students.
- Verified: `npm run build` -> 1592 modules, bundle 236.5 kB;
  `python scripts/smoke_ui.py` 11/11 pass (index, bundle, css, 6 SPA routes);
  `python scripts/smoke_api.py` 7/7 pass (mark 5, duplicates 5, unknown 8, CSV, EER 0).
- Next: P3 liveness.
