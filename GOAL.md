# GOAL.md — Smart Attendance System

Operating manual for autonomous work on this project. Read this file first, then
`PROGRESS.md`. Work top to bottom. Never skip a checkpoint.

---

## Mission

Finish the Assignment 4 project (Complex Computing Problem: Automated Attendance
via Face Recognition) to submission standard:

working system + honest evaluation + report material + demo.

Optimise for: runnable software, measured numbers, defensible decisions.
Not for: polished prose, extra features, refactors.

---

## Where the project stands (verified)

Stack: Python 3.12, OpenCV 5.1 (ONNX runtime), SQLite, Flask (to add).
No PyTorch, no YOLO, no Haar.

Models:
- `models/face_detection_yunet_2023mar.onnx` — YuNet face detector (232 KB)
- `models/face_recognition_sface_2021dec.onnx` — SFace embeddings, 128-d (38 MB)

Data:
- `dataset/<student>/` — 34 enrollment photos, 5 students
- `dataset/test/` — 15 photos + `labels.csv` (ground truth, do not edit by hand)
- `dataset/_crops/`, `dataset/_clusters/` — scratch output, safe to regenerate
- `dataset/_duplicates/` — duplicate copies, ignore
- `classroom_detector_dataset/` — YOLO-format detector data (optional ablation only)

Database `attendance.db`:
- `students(id, name)`
- `templates(id, student_id, vector BLOB, source, face_width, created_at)`
- `attendance(id, student_id, course, session, marked_at, confidence, status, source)` with UNIQUE(student_id, course, session)
- `meta(key, value)`

Scripts (`scripts/`):
`common.py` (read_image with EXIF, detect_faces multi-scale, embed_face),
`enroll.py`, `recognize.py`, `attendance.py`, `calibrate.py`, `plot_metrics.py`,
`crop_faces.py`, `cluster_faces.py`, `name_clusters.py`, `audit_enrollment.py`,
`clean_labels.py`.

Measured results so far:
- Detection: every enrollment photo yields exactly 1 face >= 80 px.
- Recognition: 64/64 labelled faces identified, 8/8 unknown faces rejected.
- Calibration: 64 genuine / 256 impostor pairs, EER 0.00% at threshold 0.48,
  genuine min 0.489, impostor max 0.464.

---

## Hard constraints

1. **Do not edit `dataset/test/labels.csv` by hand.** Only `scripts/clean_labels.py`
   may rewrite it. Never delete source photos; move to `dataset/_unused/` instead.
2. **No invented numbers.** Every metric in the report must come from a script
   output file in `runs/`. If a run fails, report the failure.
3. **Keep the CLI working.** `python scripts/<name>.py` with no arguments must
   not crash. Add argparse defaults.
4. **Log every checkpoint in `PROGRESS.md`** before starting the next task:
   timestamp, task, what changed, how it was verified, next task.
5. **CPU only.** No model download > 100 MB without recording it in `PROGRESS.md`
   and a `BLOCKED.md` note. Do not install PyTorch or ultralytics.
6. **Privacy by design.** Store embeddings, never raw faces, in the database.
   Keep the retention policy and access log requirements visible in code comments.
7. **Small diffs.** One concern per script. Do not rewrite working scripts for style.
8. **No destructive shell commands** (`rm -rf`, deleting `dataset/`, dropping tables)
   without a backup copy.
9. **Commit after every phase.** `git add -A && git commit -m "P1: <what>"`.
   The baseline is commit `8e249d8`; never force-push or rewrite history.

---

## Build order

### P0 — Data model for classes/courses

Goal: courses and sessions are first-class, not free text.

- Add `courses(id, code, title, teacher, created_at)` and
  `sessions(id, course_id, date, start_time, room, created_at)`.
- Migrate `attendance` to reference `session_id` instead of raw `course`/`session`
  strings. Keep a compatibility view or migrate existing rows.
- Add `audit_log(id, at, actor, action, detail)` for privacy requirements.
- Acceptance: `python scripts/init_db.py` creates a fresh DB; `python scripts/attendance.py
  --image X --course CODE --date YYYY-MM-DD` still works end to end.

### P1 — Teacher web UI (Flask)

One app, `app.py`, templates in `templates/`, static CSS in `static/`.

Screens:
1. **Register** — list sessions, attendance counts, links to review.
2. **Mark** — upload a class photo or pick an existing file; show annotated
   result with names/confidence; write marks; show duplicates and unknowns.
3. **Review** — flagged (status=review) rows with accept/reject buttons;
   manual correction; audit-logged.
4. **Students** — enroll a new student by uploading 3+ photos; list templates;
   delete a student (removes templates, keeps attendance history anonymised).
5. **Export** — CSV download per course/session; also full export.

Acceptance:
- `python app.py` serves on `127.0.0.1:5000`, no console errors.
- Uploading `dataset/test/IMG-20261210-WA0015.jpg` marks 5 students.
- Re-uploading the same photo marks nobody new and says so.
- Uploading `dataset/test/IMG-20261210-WA0034.jpg` marks 0-4 and states how many
  faces were unknown.
- Export button returns a CSV with the same columns as `runs/attendance.csv`.
- Deleting a student removes their templates only.

### P2 — Liveness (anti-spoofing), two strategies

Strategy A (passive): **LBP texture analysis**. Compute LBP histograms on the
face crop; classify print/screen vs live using a threshold tuned on available
spoof samples. Fast, no model.

Strategy B (active): **blink challenge**. Show a prompt, capture a short burst,
measure eye-region variation across frames. Reject if no blink.

Data: real spoof samples must be captured by the student (print, phone screen,
video replay) or downloaded from the Kaggle sets listed in the chat. If data is
absent, write `BLOCKED.md` and ship the code with a `--demo` path that scores
whatever sample folder is provided.

Acceptance:
- `python scripts/liveness.py --image X` returns `live`/`spoof` + score.
- `python scripts/evaluate_liveness.py --dir sample_spoofs --dir-real sample_real`
  writes `runs/liveness.csv` with APCER and BPCER per attack type.
- Both strategies are reported side by side, with latency.

### P3 — Evaluation package

- Threshold sweep already exists (`calibrate.py`). Extend to:
  - subgroup breakdown (lighting, distance, occlusion: glasses/cap, angle),
  - robustness set: blurred, darkened, downscaled copies of the test photos,
  - latency benchmark per stage (detect, embed, match) on this machine,
  - ablation: threshold 0.40 vs 0.48 vs 0.55, with and without liveness.
- Every run writes a CSV under `runs/` and a row in `PROGRESS.md`.
- Acceptance: `python scripts/evaluate_all.py` reproduces every table in one command.

### P4 — Report material

- `REPORT_UPDATE.md`: table skeletons filled with real numbers from `runs/`,
  section headings matching the assignment rubric, and the limitations list.
- `README.md`: setup, reproduction commands, hardware used, dataset description.
- `DEMO_SCRIPT.md`: 10-minute walkthrough including one live spoof attempt.
- Do not write prose padding. Bullet points and numbers only.

---

## Definition of done

1. `python app.py` → usable UI, all five screens working on fresh data.
2. `python scripts/evaluate_all.py` → all CSVs regenerate without errors.
3. `README.md` lets a stranger reproduce enrollment, marking and evaluation.
4. `REPORT_UPDATE.md` has no empty metric cells.
5. `PROGRESS.md` ends with a "resume here" line.

---

## Blockers that need the human

Write these to `BLOCKED.md` and keep working on the next independent task.

- Kaggle spoof datasets (login required) — must be downloaded manually.
- Visual/UI judgement — screenshots need a human eye.
- Recording the demo video.
- Consent forms and any new participants' photos.

---

## Anti-patterns (do not)

- Hardcoding student names into templates or the UI.
- Reporting accuracy without saying how many samples it came from.
- Lowering the threshold until results look good.
- Deleting `dataset/_duplicates` or `_unused` folders.
- Adding new pip dependencies beyond flask, opencv-python, numpy, pillow, matplotlib
  without noting it.
