# GOAL.md — Smart Attendance System (React + FastAPI)

Operating manual for autonomous work. Read this file, then `PROGRESS.md`, then
`BLOCKED.md` if present. Work top to bottom. Never skip a checkpoint.

---

## Mission

Finish Assignment 4 (Complex Computing Problem: Automated Attendance via Face
Recognition) to submission standard:

working product + honest evaluation + report material + demo script.

Optimise for: a system that runs, a UI that looks like real software, numbers
that come from real runs.

---

## Verified state

Python 3.12.10, Node 24.15.0, npm 11.12.1. OpenCV 5.1 (ONNX), SQLite.
No PyTorch, no YOLO, no Haar.

Models:
- `models/face_detection_yunet_2023mar.onnx` — YuNet detector (232 KB)
- `models/face_recognition_sface_2021dec.onnx` — SFace embeddings, 128-d (38 MB)

Data:
- `dataset/<student>/` — 34 enrollment photos, 5 students
- `dataset/test/` — 15 photos + `labels.csv` (ground truth; edit only via `clean_labels.py`)
- `dataset/_crops/`, `_clusters/` — scratch, regenerable
- `classroom_detector_dataset/` — optional YOLO ablation only

DB `attendance.db`: `students`, `templates`, `attendance`, `meta`.

Scripts: `common.py` (EXIF-safe `read_image`, multi-scale `detect_faces`,
`embed_face`), `enroll.py`, `recognize.py`, `attendance.py`, `calibrate.py`,
`plot_metrics.py`, plus data-prep helpers.

Measured: 64/64 labelled faces identified, 8/8 unknowns rejected,
EER 0.00% at threshold 0.48 (64 genuine / 256 impostor pairs).

---

## Target architecture

```
server/            FastAPI (Python) — all recognition logic stays here
  app.py           app factory, CORS, static SPA mount
  api.py           routes
  db.py            schema + queries
  faces.py         wraps scripts/common.py
web/               React + Vite + Tailwind
  src/pages/       Dashboard, Mark, Review, Students, Sessions, Results
  src/components/  layout, table, upload, toast, confidence badge
  vite.config.js   dev proxy /api -> :8000
```

Run:
- dev: `uvicorn server.app:app --reload --port 8000` + `npm --prefix web run dev` (:5173)
- demo: `npm --prefix web run build` then `uvicorn server.app:app --port 8000`
  serves the built SPA at `http://127.0.0.1:8000`

---

## Hard constraints

1. **Do not edit `dataset/test/labels.csv` by hand.** Only `scripts/clean_labels.py`.
   Never delete source photos; move to `dataset/_unused/`.
2. **No invented numbers.** Every reported metric must come from a file in `runs/`.
3. **Keep both entry points working:** `python scripts/<name>.py` (no args, no crash)
   and `uvicorn server.app:app`.
4. **Log every checkpoint to `PROGRESS.md`:** timestamp, task, files changed,
   how verified, next task.
5. **Commit after every phase:** `git add -A && git commit -m "P2: react ui"`.
   Baseline commit `c8dafb2`. Never rewrite history.
6. **Dependencies:** backend — fastapi, uvicorn, python-multipart, plus existing.
   Frontend — react, react-router-dom, tailwindcss, lucide-react, vite.
   Anything else needs a note in `PROGRESS.md`.
7. **Privacy:** store embeddings only, never raw faces in the DB. Audit-log deletes.
8. **CPU only.** No model downloads over 100 MB without a `BLOCKED.md` note.

---

## P0 — Schema: courses and sessions (30 min)

- `courses(id, code UNIQUE, title, teacher, created_at)`
- `sessions(id, course_id, date, start_time, room, created_at)`
- `attendance` gains `session_id` FK; keep `status` (`ok|review|manual|absent`)
- `audit_log(id, at, actor, action, detail)`
- `scripts/init_db.py` creates everything on a fresh DB, seeds one course.
- Migrate existing rows; `scripts/attendance.py` CLI must still work.

**Accept:** fresh `python scripts/init_db.py` then `--image` run marks 5 students.

---

## P1 — FastAPI (45–60 min)

Routes (JSON unless noted):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | `{status, templates, students}` |
| GET | `/api/students` | list with template counts |
| POST | `/api/students` | multipart: name + images[] → enroll, returns created |
| DELETE | `/api/students/{id}` | delete templates, anonymise attendance |
| GET/POST | `/api/courses` | list / create |
| GET/POST | `/api/sessions` | list (filter by course) / create |
| POST | `/api/mark` | multipart: session_id + image → per-face results |
| GET | `/api/attendance` | filter by session |
| PATCH | `/api/attendance/{id}` | `{status}` accept/reject correction |
| GET | `/api/attendance.csv` | CSV download |
| GET | `/api/metrics` | calibration rows for the Results page |
| POST | `/api/liveness` | multipart image → `{live, score, strategy}` |

`POST /api/mark` response:
`{marked:[{student, confidence, status}], duplicates:[...], unknown:2, faces:12,
 annotated_png_base64:"..."}`.

**Accept:** `curl` each route returns 2xx; mark twice → duplicates only.

---

## P2 — React UI (90–150 min) — the visible deliverable

Quality bar: looks like a real admin product, not a bootcamp demo.

- Sidebar nav with icons (lucide-react), active state, app name, template count
- Light theme, one accent colour, consistent 8px spacing scale, rounded-xl cards
- Tables with sticky header, zebra-free but bordered rows, empty states
- Upload zone: drag-and-drop, preview, progress state, error toast
- Confidence badge: green ≥0.60, amber 0.48–0.60, red unknown
- Toasts for success/error; skeleton/spinner while waiting
- Responsive down to 1280 px; no horizontal scroll on tables

Pages:
1. **Dashboard** — counts (students, sessions, marks today), last session summary,
   quick links.
2. **Mark** — pick session, drop photo, POST `/api/mark`, show annotated image +
   result table (name / confidence / status / unknown rows).
3. **Review** — flagged rows, Accept/Reject, manual "mark present" for a student.
4. **Students** — table, enroll modal (name + multi-file), delete with confirm.
5. **Sessions** — courses and sessions CRUD, per-session attendance count.
6. **Results** — FAR/FRR/EER from `/api/metrics`, threshold slider, the three PNGs
   from `runs/` served statically.

**Accept:** `npm run build` succeeds with no warnings that break the build; the
built app works from `http://127.0.0.1:8000`; marking `IMG-20261210-WA0015.jpg`
shows 5 names; marking `WA0034.jpg` shows 4 names + 8 unknown; second mark of the
same photo shows duplicates.

---

## P3 — Liveness, two strategies (60–90 min)

- **A. LBP texture** (passive): LBP histogram on the face crop, threshold tuned on
  available samples; returns `spoof` for print/screen.
- **B. Blink challenge** (active): capture 5–10 frames, measure eye-region change;
  reject if no blink.

`scripts/liveness.py --image X` → `live|spoof score=…`
`scripts/evaluate_liveness.py --real DIR --spoof DIR` → `runs/liveness.csv`
with APCER/BPCER per attack type.

If spoof data is missing: implement fully, add `--demo` mode with synthetic
degradation, and log the block in `BLOCKED.md`.

---

## P4 — Evaluation package (40–60 min)

`scripts/evaluate_all.py` runs everything and writes CSVs to `runs/`:
threshold sweep (exists), robustness (blur/darken/downscale), latency per stage,
threshold ablation, liveness ablation. Every table names its sample count.

---

## P5 — Report material (30–40 min)

- `README.md` — setup, run, reproduce, hardware, dataset description, consent note
- `REPORT_UPDATE.md` — section headings matching the rubric, tables filled from
  `runs/`, limitations (small population, same-session photos, 0% EER is not
  deployment evidence, greedy label assignment bias)
- `DEMO_SCRIPT.md` — 10-minute walkthrough including one live spoof attempt

---

## Definition of done

1. `uvicorn server.app:app --port 8000` serves a working React UI, all 6 pages.
2. `python scripts/evaluate_all.py` regenerates every CSV without error.
3. `README.md` lets a stranger reproduce enrollment, marking, evaluation.
4. `REPORT_UPDATE.md` has no empty metric cells.
5. `PROGRESS.md` ends with "resume here: …".

---

## Blockers needing the human

Kaggle spoof data (login), visual judgement of the UI, demo recording, consent
forms. Log to `BLOCKED.md`, continue with the next independent task.

---

## Anti-patterns

- Hardcoding student names or a "demo mode" that fakes recognition.
- Fake loading states that do not correspond to real work.
- Reporting accuracy without sample counts.
- Lowering the threshold until numbers look good.
- Deleting `dataset/` content or `attendance.db` without a backup.
- Adding auth, Docker, or multi-tenancy — not required, not marked.
