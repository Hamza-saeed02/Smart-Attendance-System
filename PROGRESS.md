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
## 2026-12-12 — P3 liveness (two strategies)

- Files: `scripts/liveness.py`, `scripts/evaluate_liveness.py`,
  `server/api.py` (strategy + frame list), `web/src/pages/Liveness.jsx`.
- Passive: 256-bin LBP chi-square vs enrollment-face histogram, calibrated cutoff
  d0=0.0395, score 0.5 at cutoff. Active: 8-frame eye-band motion ratio,
  threshold 1.8.
- Verified: `python scripts/liveness.py --image .../WA0015.jpg` -> live 0.870;
  `evaluate_liveness.py` -> 72 real / 216 synthetic spoof faces, BPCER 13.9%,
  APCER print 37.5% / screen 93.1% / replay 12.5%, 1.9 ms/face; blink 8/8 replay
  rejected, 7/8 simulated live passed.
- Honest gap: spoof samples synthetic, real captures blocked (`BLOCKED.md`).

## 2026-12-12 — P4 evaluation package

- Files: `scripts/evaluate_robustness.py`, `scripts/evaluate_all.py`.
- `evaluate_all.py` runs calibration, plots, robustness/latency/ablation and
  liveness, then writes `runs/summary.json`.
- Verified: clean 64/64, blur 53/64, dark 64/64, downscale 57/64, wrong identity 0;
  detect 141.1 ms/photo, embed 9.1 ms/face, match 0.04 ms/face; ablation FAR 3.91%
  @0.40, 0/0 @0.48, FRR 3.12% @0.55.
- Next: P5 report material.

## 2026-12-12 — P5 report material + final verification

- Files: `README.md`, `REPORT_UPDATE.md`, `DEMO_SCRIPT.md`, `BLOCKED.md`.
- Verified: `python scripts/smoke_api.py` 14/14, `scripts/smoke_ui.py` 11/11,
  `scripts/evaluate_all.py` completes and writes every CSV/PNG.
- Resume here: project complete for submission except human-only items in
  BLOCKED.md (real spoof captures, UI screenshot review, demo recording, consent
  forms, team contribution table).
## 2026-12-12 — UI screenshot review + demo data tidy

- Files: `web/src/pages/{Review,Mark,Liveness,Results}.jsx`,
  `scripts/smoke_api.py`, `BLOCKED.md`, `REPORT_UPDATE.md`.
- Rendered all seven routes with headless Chrome at 1600x1100
  (`runs/ui_*.png`). Fixes: session dropdowns show course / date / start time
  (same-day sessions were indistinguishable); liveness cards size to content;
  clearer wording on the evaluation caveat.
- Demo database tidied: six smoke-test registers removed; now 4 sessions
  (2026-12-11 legacy + 09:00, 10:00, 11:00 on 2026-12-12), 20 marks, 5 students.
- `smoke_api.py` now deletes the two registers it creates and the anonymised
  rollback student, so repeat runs no longer pollute the demo.
- Verified: `npm --prefix web run build` ok (236.6 kB); `smoke_api.py` 14/14;
  `smoke_ui.py` 11/11; DB still 4 sessions / 20 marks / 5 students afterwards.
- Next: human-only items in BLOCKED.md; otherwise submission-ready.
## 2026-12-12 — reproducibility pass + DoD check

- `scripts/evaluate_liveness.py` now seeds NumPy before generating spoof
  proxies: print APCER was drifting (37.5% -> 41.7% -> 40.3%) because paper
  grain used an unseeded RNG. Seeded result: print 40.3%, screen 93.1%,
  replay 12.5%, overall 48.6%, BPCER 13.9%.
- `python scripts/evaluate_all.py` re-run end to end: exit 0; EER 0.00% @0.48,
  clean 64/64, blur 53/64, dark 64/64, downscale 57/64, detect 133.34 ms,
  embed 8.38 ms, match 0.04 ms; blink 7/8 live proxies pass, 8/8 replay
  rejected.
- Docs synced to the current `runs/` files (README, REPORT_UPDATE 5.5/5.6/6).
  Note added that wall-clock latency moves ~10% between runs.
- Rebuilt web bundle (`npm --prefix web run build`), smoke_api 14/14,
  smoke_ui 11/11 after the rebuild.

Resume here: Definition of Done met except human-only items in BLOCKED.md —
real spoof/liveness captures, in-browser interaction check, demo recording,
consent forms, team contribution table.
## 2026-12-12 — multi-photo marking, course list, enrollment polish

- `server/api.py` /api/mark accepts `file` (old contract) or `files` (UI queue):
  one request, per-photo annotated frame, totals aggregated; duplicates still
  enforced by UNIQUE(student_id, session_id).
- `web/src/pages/Mark.jsx`: photo queue (multi-select, drag-drop, per-photo
  remove, clear all), per-photo liveness verdicts with spoof photos skipped,
  thumbnail chips and annotated image per photo.
- `web/src/pages/Students.jsx`: enrollment list is append-only with a remove
  button per photo; fixed the stale "folder names" hint.
- `scripts/db.py`: seeds five courses (AI, DAA, OS, CA, TA) idempotently;
  applied to the demo DB. `Sessions.jsx` now lists courses with session counts.
- Verified: build ok (240.8 kB), `smoke_api.py` 16/16 (new two-photo check:
  9 faces / 5 marked / 4 duplicates / 2 annotated frames), `smoke_ui.py` 11/11.
- Mark page screenshots: `runs/ui_mark3.png`, `runs/ui_sessions4.png`.

Resume here: human-only items in BLOCKED.md; feature requests from the user are
implemented and verified.

## 2026-12-12 — course rosters, manual register, session lifecycle

- Schema v4: `course_students(course_id, student_id)` scopes recognition to the
  selected course. Migration backfills AI and any historical attendance rosters.
- `server/api.py`: roster list/add/remove; session roster with present/absent/
  clear; clear-session; student enrollment accepts zero photos (manual-only);
  course list returns roster size. `_load_templates` now joins the roster.
- Mark page: Photos/Manual switch. Manual lists the full roster with one compact
  Present/Absent control per row, per-entry clear, Add student to this class
  (photos optional), Clear entries in this session. Deep link `?mode=manual`.
- Sessions page: New session has an inline New course panel; the created course
  is selected immediately. Sessions can be cleared or deleted.
- Students page: course filter, per-course chips, Add to course, optional photos.
- Review manual entry now lists only the session's roster and disables students
  already marked.
- Tests: `smoke_api.py` 21/21 (course roster sizes, roster endpoint, default
  absent, present/clear toggles, clear-session); `smoke_ui.py` 11/11; roster API
  script 15/15; manual UI screenshots `runs/ui_mark_manual2.png`,
  `runs/ui_sessions5.png`, `runs/ui_review3.png`.
- Demo DB tidied back to 4 AI sessions, 20 marks, 5 students, 1 roster.

## 2026-12-12 — no native confirms, photo-first liveness, live camera

- Removed every `window.confirm` (session delete/clear, manual clear, student
  delete): the action runs immediately and a toast reports the result.
- Liveness page rebuilt around the single-photo check: upload one photo ->
  Real person / Printed photo suspected / Phone screen suspected, per face.
  Blink challenge moved below as an optional second check.
- `scripts/liveness.py`: `photo_features` (LBP distance, sharpness, gradient,
  FFT HF/MF energy, moire peak + peak fraction, noise, saturation) feeding a
  logistic model `runs/liveness_model.npz`; `check_photo_all` scores every
  face. Falls back to calibrated LBP distance without a model.
- `scripts/train_liveness.py`: trains on real enrollment/test faces vs
  print/screen/replay samples (`runs/spoof_images`, or real captures dropped
  into `liveness_data/print|screen|replay|real`). Training accuracy on 314
  faces: real 88/98, print 70/72, replay 69/72, screen 40/72 (screens are the
  weak spot; samples are synthetic proxies, so treat as optimistic).
- Live camera attendance: Mark page Photos / Live camera / Manual. Browser
  sends a frame about every 1.2 s to `POST /api/live-frame`, which matches
  roster faces, marks present once per session (source `live camera`), and
  returns an annotated frame + seen/marked lists.
- Verified: live-frame API test 4/4 (5 marked, repeat frame idempotent,
  real photo live 5/5, print photo spoof 0/5); `smoke_api.py` 21/21
  (baseline-relative template count), `smoke_ui.py` 11/11; screenshots
  `runs/ui_liveness3.png`, `runs/ui_mark_live.png`.

## 2026-12-12 — anti-spoof gate on live camera + neural FAS model

- Bug found by user: live camera had NO liveness check - a phone photo of
  hamza was marked present. Fixed in `/api/live-frame`: `check_liveness`
  (default on) runs `check_photo` per recognised face; spoof -> `blocked`,
  never marked; live verdicts need 2 consecutive frames before marking
  (`pending` on the first). UI shows Confirming + Blocked-as-spoof lists
  with suspected source and neural P(spoof).
- Neural model: ResNet-18 on CelebA-Spoof (`models/anti_spoof_resnet18_fp16.onnx`,
  fetched by `scripts/fetch_fas_model.py`; non-commercial research licence).
  Combined in `check_photo`: spoof if texture model OR neural model says so.
  Measured here: real faces 100% live (91/91), synthetic proxies 97-100%
  live - digital degradations have no physical artifacts, so the neural
  model cannot be validated on them; it targets real print/screen captures.
- MiniFASNetV2 ONNX was tried first and rejected: it scored every face
  (real included) as replay>=0.99 under documented preprocessing.
- `onnxruntime` added to requirements (FAS inference; cv2.dnn fallback).
- Verified: gate test 5/5 (pending->marked->already; print blocked 5/5;
  gate-off control marks); `smoke_api.py` 24/24 incl. 3 live-gate checks,
  `smoke_ui.py` 11/11; screenshot `runs/ui_mark_live2.png`.
- No new model folder was found on this machine despite the user's message
  (searched project, Downloads, Desktop, Documents, E:\BULC\5th).

## 2026-12-12 — assignment deliverables: report, consent form, demo video

- Read the CCP brief (Ass-4 docx): report 12-18 pp, code+README, dataset
  description + consent template, demo <=10 min incl. live spoof attempt,
  individual contribution statement.
- `scripts/build_report.py` -> `deliverables/Attendance_System_Report.docx`
  (simple wording; stakeholders, threat model, conflicts, dataset honesty
  table, design, 9 UI screenshots, FAR/FRR/EER + ablation + robustness +
  latency + APCER/BPCER, fairness note, recommendation "supervised pilot",
  references, run instructions, contribution-statement appendix) and
  `deliverables/Consent_Form.docx`.
- `scripts/capture_screenshots.py` (Playwright + system Chrome): 12 real UI
  screenshots incl. a live two-photo marking result and print-spoof verdict.
- `deliverables/DATASET_DESCRIPTION.md`: required-vs-actual table, ethics.
- `scripts/build_demo_video.py` -> `deliverables/Demo_Video.mp4` (4:45,
  720p, edge-tts neural narration over real screenshots; includes the
  blocked-spoof scene). Verified duration/streams/audio levels.
- Human still to do: fill names/roll numbers + contributions, sign/print
  consent forms, optional real phone-to-webcam capture for the demo.

## 2026-12-12 — spoof fix: CASIA-FASD physical data + combined ensemble

- User report: real face in front of webcam was flagged spoof; a phone photo
  of hamza was recognised. Diagnosis with real data: downloaded CASIA-FASD
  (250 real / 250 print / 250 HR-replay frames into gitignored liveness_data/)
  plus webcam-simulated versions of our own photos; retrained texture model
  on 1,150 faces (was 314 synthetic-only).
- Measured: either-or rule false-flagged 76% of CASIA reals; combined rule
  (0.55*neural + 0.45*texture >= 0.55) false-flags 37.6% of CASIA reals
  (tight crops, harder domain) and 0% of our real photos, while blocking
  CASIA print 98.8% and replay 80.8%. `check_photo` now returns the combined
  score with both sub-scores.
- Synthetic digital print proxies are no longer used as blocking evidence
  (they carry no physical artifact; the neural model passes them).
- Fixed streak leak: SQLite reuses session ids after deletion, so streaks
  now expire after 60 s idle.
- Rebuilt screenshots (CASIA warped-photo attack blocked, score 0.025),
  report liveness section, and demo video scene/narration.
- Verified: smoke_api 24/24 (incl. live pending->marked and CASIA print
  photo-check spoof); physical CASIA samples via API: print comb 0.975
  spoof, replay 0.613 spoof, real 0.271 live.
