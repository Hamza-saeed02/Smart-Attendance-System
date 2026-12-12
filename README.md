# Attend — Smart Attendance System

Automated attendance from a single class photo. Face detection (YuNet) and
recognition (SFace) run on CPU through OpenCV's ONNX runtime. A FastAPI backend
serves a React admin UI; attendance lives in SQLite.

Assignment 4 — Complex Computing Problem, BSCS 5, Bahria University.

## What it does

- Enroll students into a course from 3–15 photos each (embeddings only, never
  raw faces), or add them manual-only with no photos
- Each course has its own roster: recognition only compares students on that
  roster, so a student enrolled in another subject is reported as unknown
- Upload one or more class photos → every face is detected, matched and marked;
  photos can be removed from the queue before marking
- Manual class register: every student on the roster is listed and can be marked
  present or absent with one click; entries can be cleared individually or for
  the whole session
- Live camera attendance: enrolled students appearing in a webcam frame are
  recognised (roster-scoped) and marked present automatically, behind an
  anti-spoof gate (texture model + neural FAS; printed photos and phone
  screens are blocked, a real face needs two consecutive live frames)
- Scores below 0.48 are reported as unknown, 0.48–0.55 are marked but flagged
- Teacher review queue with accept / reject / manual entry (roster-scoped)
- Courses and sessions, inline new-course creation, per-session CSV export;
  sessions can be cleared or deleted for a fresh start
- Passive single-photo liveness check (real face vs printed photo / phone
  screen, trained by `scripts/train_liveness.py`) + active blink challenge
  (webcam burst)
- Evaluation page with EER, ROC/DET plots and a threshold explorer

## Requirements

- Windows / Linux / macOS, CPU only (no GPU, no PyTorch)
- Python 3.12, Node 18+ (built with Node 24, npm 11)
- Models (already in `models/`, ~62 MB total):
  - `face_detection_yunet_2023mar.onnx` - OpenCV Zoo
  - `face_recognition_sface_2021dec.onnx` - OpenCV Zoo
  - `anti_spoof_resnet18_fp16.onnx` - neural anti-spoof
    (`python scripts/fetch_fas_model.py`; CelebA-Spoof ResNet-18,
    non-commercial research licence)

## Install

```bash
pip install -r requirements.txt
npm --prefix web install
```

## Run

Development (two terminals):

```bash
uvicorn server.app:app --reload --port 8000
npm --prefix web run dev
```

Demo / production (one URL):

```bash
npm --prefix web run build
uvicorn server.app:app --port 8000
```

Open <http://127.0.0.1:8000>.

## Reproduce from raw data

```bash
# 1. database + schema (safe to re-run; seeds AI, DAA, OS, CA, TA)
python scripts/init_db.py

# 2. enrollment: dataset/<student>/*.jpg -> attendance.db
python scripts/enroll.py

# 3. mark one photo from the CLI
python scripts/attendance.py --image "dataset/test/IMG-20261210-WA0015.jpg" --course AI --date 2026-12-12

# 4. all evaluation tables (writes runs/*.csv, runs/*.png)
python scripts/evaluate_all.py

# 5. liveness on one photo
python scripts/liveness.py --image path/to/face.jpg

# 5b. (re)train the passive photo liveness model (real vs print/screen)
python scripts/train_liveness.py
```

Optional checks:

```bash
python scripts/audit_enrollment.py        # one face per enrollment photo, size check
python scripts/db_info.py                 # schema + row counts
python scripts/smoke_api.py               # needs uvicorn running on :8000
python scripts/smoke_ui.py                # needs the built SPA + uvicorn
```

Reset the database (keeps photos):

```bash
python scripts/enroll.py --rebuild
```

## Layout

```
scripts/          recognition, enrollment, attendance, evaluation, liveness
server/           FastAPI app + routes (app.py, api.py)
web/              React 18 + Vite + Tailwind SPA
models/           YuNet + SFace ONNX (downloaded, not trained)
dataset/          enrollment photos per student, test/ with labels.csv
runs/             generated metrics, plots, annotated images
classroom_detector_dataset/   optional YOLO-format detector data (not used in the pipeline)
```

## Data rules

- `dataset/test/labels.csv` records which identities appear in each test photo.
  Only `scripts/clean_labels.py` may rewrite it.
- Enrollment photos and test photos are disjoint; no test image is used to build
  a template.
- Only embeddings (`templates.vector`) are stored. Source photos stay in
  `dataset/` and never enter the database.
- Photos are optional at enrollment. A manual-only student has no templates and
  is never matched by the face pipeline; they appear only in the class register.
- A student's templates are shared across courses, but matching is restricted to
  the selected course's roster (`course_students`).
- Delete a student in the UI: templates are removed, attendance history is kept
  under an anonymised name and the action is written to `audit_log`.
- `.gitignore` excludes `dataset/`, `models/`, `runs/`, `web/node_modules/`.

## Measured results (this machine)

| Metric | Value | Samples |
|---|---|---|
| Recognition EER | 0.00% at threshold 0.48 | 64 genuine / 256 impostor pairs |
| Test faces identified | 64/64 | 15 photos, 5 identities, 8 unknown faces |
| Unknown faces rejected | 8/8 | most similar score ≤ 0.384 |
| Robustness: clean | 100% | 64 faces |
| Robustness: blur (σ=2) | 82.8% | 64 faces |
| Robustness: 45% brightness | 100% | 64 faces |
| Robustness: 50% downscale | 89.1% | 64 faces |
| Wrong-identity matches | 0 | all conditions |
| Latency detect | 133 ms/photo | 10 photos |
| Latency embed | 8.4 ms/face | 44 faces |
| Liveness LBP BPCER / APCER | 13.9% / 48.6% | 72 real / 216 synthetic spoof faces |
| Blink replay rejected | 8/8 | 16 synthetic sequences |

Details and caveats: `REPORT_UPDATE.md`, raw data in `runs/summary.json`.
Liveness spoof samples are synthetic proxies — see `BLOCKED.md`.

## Hardware used

Windows 11, Python 3.12.10, OpenCV 5.1 CPU build, Node 24.15.0.
No GPU. Detection dominates runtime; embedding is ~8.4 ms per face.

## Privacy

- Consent is required from every enrolled person; forms are kept out of git.
- Embeddings are not reversible to a photo, but they are still biometric data:
  restrict access to the machine running the app.
- This build has no authentication; run it on localhost, not a public network.
