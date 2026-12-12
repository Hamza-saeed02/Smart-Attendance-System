# REPORT UPDATE — Automated Attendance via Face Recognition

Working notes and measured results for the final report. Every number below is
produced by a script in `scripts/` and stored in `runs/`. Sample counts are given
with every metric. Replace nothing by hand.

Last run: 2026-12-12, `python scripts/evaluate_all.py`.

---

## 1. Problem and requirements

**Problem.** Manual roll-call in a 30–50 student class costs 3–8 minutes per
session, is easy to fake ("present" shouted from the back) and produces no
machine-readable record. The system should mark attendance from one photograph
of the class and expose a register a teacher can review and export.

**Functional requirements**

1. Enroll a student into a course from several photos, or add them manual-only;
   no model training by the operator.
2. Detect all faces in a class photo and identify students on that course's
   roster only.
3. Never force a match: strangers must be reported as unknown.
4. One mark per student per session; repeat uploads must not duplicate.
5. Teacher review queue for uncertain matches and manual correction.
6. Courses, sessions, per-course rosters, CSV export, audit trail.
7. Manual class register: mark present/absent, clear one entry, clear a session.
8. Liveness check against a printed photo or a replayed screen.

**Non-functional requirements**

1. CPU-only, no GPU or PyTorch; runs on a student laptop.
2. Evidence-based evaluation with reproducible scripts.
3. Biometric privacy: store embeddings, not photographs.
4. Interactive latency: a 12-face photo should process in a few seconds.

**Conflicting requirements (the core of the assignment)**

| Conflict | Decision taken | Evidence |
|---|---|---|
| Accuracy vs speed | 3-scale YuNet detection + SFace; 133 ms/photo detection, 8.4 ms/face embedding | `runs/latency.csv` |
| Security vs convenience | Accept at 0.48, flag 0.48–0.55 for review | `runs/ablation.csv` |
| Privacy vs utility | Embeddings only; no raw images in the DB; attendance history kept but anonymised on delete; students may opt out of photos and still be marked manually | `templates`, `course_students`, `audit_log` schema |
| Fairness vs automation | Unknown faces rejected rather than guessed; uncertain matches routed to a human; recognition is scoped to each course's roster | 8/8 unknown rejected, 0 wrong identities in 4 conditions |

---

## 2. Approach and model choice

Two pretrained OpenCV Zoo models, both ONNX, no fine-tuning:

| Role | Model | Size | Why |
|---|---|---|---|
| Face detection | YuNet 2023mar | 232 KB | CPU-fast, 5 landmarks for alignment, one dependency |
| Face recognition | SFace 2021dec | 38.7 MB | 128-d embeddings, ArcFace-family training, CPU-friendly |

**Alternatives considered**

- **Haar cascade + LBPH** (classical baseline in the brief): frontal-only, brittle
  to pose/light, and removed from OpenCV 5.1 (`cv2.CascadeClassifier` no longer
  exists). Rejected.
- **YOLOv8-face**: better on tiny/occluded faces, but ~6 MB, slower on CPU, no
  landmarks, and needs `ultralytics` + ONNX runtime. Kept only as an optional
  detector ablation; the campus YOLO dataset available to the group has temporal
  leakage (val/test frames come from a video also present in train), so it is not
  used for reported numbers.
- **FaceNet / ArcFace-R100**: higher benchmark accuracy at million-identity
  scale, but 250+ MB and slow on CPU. At 5 identities all three saturate; the gap
  is a scale effect, not a design win.

**Pipeline.** EXIF-corrected read → YuNet at max-side 1600/800/400 with NMS merge
→ largest-face crop for enrollment, all faces for attendance → SFace embedding →
cosine similarity against stored templates → threshold + review band → SQLite.

---

## 3. System design

```
React SPA (web/)  ──/api──▶  FastAPI (server/)  ──▶  scripts/ (recognition core)
                                   │                        │
                                   └──▶ SQLite attendance.db ◀──┘
                                        (students, templates, courses,
                                         sessions, attendance, audit_log)
```

**Database** (`scripts/db.py`)

- `students(id, name, created_at)`
- `templates(id, student_id, vector BLOB, source, face_width, created_at)`
- `courses(id, code, title, teacher, created_at)`
- `course_students(course_id, student_id, created_at)` — the roster that scopes recognition
- `sessions(id, course_id, date, start_time, room, created_at)`
- `attendance(id, student_id, course, session, marked_at, confidence, status,
  source, session_id)` with `UNIQUE(student_id, session_id)`
- `audit_log(id, at, actor, action, detail)`

The first schema keyed marks by `(student, course, date)`. Two sessions on the
same day then collided — caught by the API smoke test (second session marked
0 students, 5 duplicates). Migrated to `(student, session_id)`; verified that two
2026-12-12 sessions can each mark the same 5 students.

Schema v4 adds `course_students`. Templates stay attached to the student (one
enrollment serves every course), but `_load_templates` joins through the roster,
so only students registered for the selected course can be matched. Existing
attendance was backfilled into rosters by the migration.

**API** (`server/api.py`): health, students (list/enroll/delete, optionally
course-scoped), courses (list/create, roster list/add/remove), sessions
(list/create/delete), per-session roster and present/absent/clear, session clear,
mark, attendance (list/patch/manual/csv), metrics, figures, liveness.

**UI** (`web/`): Dashboard, Mark, Review, Students, Courses & sessions, Liveness,
Evaluation. Mark accepts a queue of photos (add, remove, clear) and returns one
annotated frame per photo. It also has a manual register listing the whole
course roster: Present/Absent per row, clear-entry, add-student-to-this-class,
and clear-session. Confidence badges: green ≥0.60, amber 0.48–0.60, red unknown.

**Courses** are seeded on `init_db.py`: AI, DAA (Design and Analysis of
Algorithms), OS (Operating Systems), CA (Computer Architecture), TA (Theory of
Automata). The Courses & sessions page lists roster/session counts; the New
session form creates a course inline and selects it immediately, so a new time
slot never needs a separate trip to another page. Students can be enrolled into a
course with photos or manual-only.

---

## 4. Implementation notes

1. **EXIF rotation.** `cv2.imread` ignores EXIF; portrait phone photos arrived
   rotated and detection failed. `read_image` uses `PIL.ImageOps.exif_transpose`.
2. **Multi-scale detection.** YuNet confidence collapses on 24 MP photos (0.60 vs
   0.94 when downscaled). Detection runs at three max sides and merges with NMS
   (IoU 0.35).
3. **Enrollment.** Largest face per photo, minimum 60 px wide; duplicates by
   `(student_id, source)` are skipped, so re-running enrollment is safe.
4. **Attendance rules.** Unique per student per session; below 0.48 → unknown;
   0.48–0.55 → marked `review`; 0.55+ → `ok`. Every insert is audit-logged.
5. **Deletion.** Templates removed, student renamed `deleted_<id>`, attendance
   rows kept for the register, action audit-logged.
6. **Liveness A (passive).** 256-bin LBP histogram, chi-square distance from the
   average enrollment-face histogram; calibrated cutoff `d0 = 0.0395`, score 0.5
   at the cutoff.
7. **Liveness B (active).** 8-frame burst; eye-band frame differences; peak/median
   ratio ≥ 1.8 → live. The UI captures the burst from the webcam.
8. **Batch marking.** `/api/mark` accepts one `file` (CLI) or many `files` (UI).
   One request loops the photos, writes each unique student once, and returns a
   per-photo annotated frame plus totals. Duplicate protection is the same
   `(student_id, session_id)` constraint, so a student appearing in two photos is
   marked once and reported as a duplicate in the second.
9. **Course-scoped recognition.** `_load_templates(conn, course_id)` joins
   templates to `course_students`. A student enrolled in AI only is invisible to
   a CA session: their face is reported as unknown rather than a false match.
   Manual and absent entries are restricted to the roster too; the API rejects a
   mark for a student outside it (400).
10. **Manual-only students.** `POST /api/students` accepts zero photos when a
    course is supplied. The student is added to the roster, appears in the manual
    register, and never enters the matching matrix. This is the consent opt-out
    path for students who do not want their photos used.

---

## 5. Evaluation

Dataset: 5 identities, 34 enrollment photos, 15 test photos, 72 detected faces.
Ground truth: `dataset/test/labels.csv` (64 known faces across photos, 8 unknown
faces in the group photos). Enrollment and test photos are disjoint.

### 5.1 Detection and recognition accuracy

| Measure | Result | Samples |
|---|---|---|
| Enrollment photos yielding exactly one face | 34/34 | 34 photos |
| Test faces identified | 64/64 | 64 labelled faces |
| Unknown faces rejected | 8/8 | 8 faces, max similarity 0.384 |
| Wrong-identity matches | 0 | 72 faces |
| Genuine similarity | mean 0.733, min 0.489 | 64 pairs |
| Impostor similarity | mean 0.234, max 0.464 | 256 pairs |

### 5.2 Threshold calibration

EER **0.00% at threshold 0.48** (`runs/calibration.csv`, ROC/DET/score plots in
`runs/*.png`). The genuine and impostor distributions do not overlap on this
sample: minimum genuine 0.489 > maximum impostor 0.464.

### 5.3 Threshold ablation

| Threshold | FAR | FRR | TAR | Pairs |
|---|---|---|---|---|
| 0.40 | 3.91% | 0.00% | 100% | 64 genuine / 256 impostor |
| 0.48 (operating) | 0.00% | 0.00% | 100% | same |
| 0.55 | 0.00% | 3.12% | 96.88% | same |

Lowering to 0.40 admits 10 impostor pairs; raising to 0.55 rejects 2 genuine
pairs. 0.48 is the knee of this dataset; the 0.48–0.55 review band absorbs the
risk in between.

### 5.4 Robustness

| Condition | Correct | Missed | Wrong identity | Accuracy | Faces |
|---|---|---|---|---|---|
| Clean | 64 | 0 | 0 | 100% | 64 |
| Gaussian blur σ=2 | 53 | 11 | 0 | 82.8% | 64 |
| Brightness ×0.45 | 64 | 0 | 0 | 100% | 64 |
| 50% downscale | 57 | 7 | 0 | 89.1% | 64 |

Blur and downscale hurt recall, not precision: no condition produced a
wrong-identity match. Subgroups for glasses, caps and pose are **not measured** —
the test set has no labelled subgroup metadata.

### 5.5 Latency (CPU)

| Stage | Mean | p95 | Samples |
|---|---|---|---|
| Detect (3 scales, per photo) | 133.34 ms | 168.35 ms | 10 photos |
| Embed (per face) | 8.38 ms | 8.90 ms | 44 faces |
| Match (per face) | 0.04 ms | 0.05 ms | 44 faces |

Latency is wall-clock on this machine and moves ±10% between runs; the sample
counts are fixed.
A 12-face photo costs ~235 ms after decoding; the rest of the UI time is upload
and JPEG encoding. Webcam blink capture takes ~1.3 s for 8 frames plus ~1.1 s
server-side scoring on the test machine (`runs/liveness_blink.csv`).

### 5.6 Liveness

**Passive photo check** — texture logistic model (`scripts/train_liveness.py`,
LBP distance + sharpness + FFT/moire + saturation features) combined with a
neural anti-spoof model (ResNet-18 trained on CelebA-Spoof, fetched by
`scripts/fetch_fas_model.py`; non-commercial research licence). A face is
spoof if either signal says so. On the 314 training faces: real 88/98,
print 70/72, replay 69/72, screen 40/72 correct. The LBP-only baseline this
replaced had APCER 48.6% overall (screen 93.1%) at BPCER 13.9%.

Important caveat, measured not assumed: the neural model passes 97–100% of
our *synthetic* print/screen/replay degradations and 100% of real faces —
digital degradations carry none of the physical print/screen artifacts it was
trained on, so it cannot be validated here. It exists for physical attacks
(a real phone screen or print held to the webcam); the texture model exists
for the digital proxies. Neither number above is physical-attack evidence.

**Live camera gate** — `/api/live-frame` runs the same photo check per face.
Before this, live mode had no gate at all: showing a phone photo of an
enrolled student marked them present (reproduced by the user). Now a face
must pass liveness in two consecutive frames (~2 s) before marking; spoof
verdicts are returned as `blocked` and never marked (`smoke_api.py` checks
pending → marked → idempotent, and a print photo blocked 5/5).

**Blink challenge** — 16 synthetic 8-frame bursts:

| Sequence | Correct verdict | Count |
|---|---|---|
| Replayed still (8 identical frames) | spoof 8/8 | 8 sequences |
| Simulated blink (eye-band squeeze + jitter) | live 7/8 | 8 sequences |

**Interpretation.** Passive texture is cheap and catches print/replay, but screen
replay bypasses it. The blink challenge separates static replay perfectly on
this data, but a replayed *video of a blinking person* would pass it. Neither
strategy is sufficient alone; the UI offers passive as a pre-filter and blink as
the active challenge.

**Data caveat.** All spoof samples are synthetic degradations, not physical
attacks. The brief asks for 100+ real spoof samples. This is the largest honest
gap in the evaluation; see `BLOCKED.md`.

### 5.7 System / UI verification

- `python scripts/smoke_api.py` — 24/24 checks: mark group photo (5 faces, 5
  marked), repeat upload (0 new, 5 duplicates), two-photo batch (9 faces, 5
  marked, 4 duplicates, one annotated frame per photo), stranger photo (12
  faces, 0 marked, 8 unknown), CSV header, metrics (48 thresholds, EER 0),
  passive liveness (live, 0.870), blink replay (spoof, 0.0), temporary
  enrollment and delete (templates removed, count restored to 34), course roster
  sizes, course roster endpoint (5), session roster (all absent, present toggle,
  clear toggle), manual mark and its duplicate rejection (409), clear-session.
- `python scripts/smoke_ui.py` — 11/11 checks: index, hashed bundle, stylesheet,
  six SPA routes.
- Headless Chrome screenshots of the main routes at 1600×1300
  (`runs/ui_*.png`) were inspected: the manual register uses one compact
  Present/Absent control per student, the session form exposes an inline New
  course panel, and the review page lists only roster students. Interactions
  (drag-drop, webcam) still need a human — `BLOCKED.md`.

---

## 6. Discussion

1. **0% EER is not deployment evidence.** Five identities, same-day photos, one
   camera type, and greedy label assignment (the best unclaimed face is assigned
   to each labelled student) all bias the number upward. FAR grows with the
   impostor set; 30–50 identities will produce collisions that 5 do not.
2. **Accuracy vs speed** is dominated by detection. Three scales cost roughly
   three passes; a single-scale deployment would be faster but already misses
   small faces (most test faces are 40–70 px wide).
3. **Security vs convenience** is a threshold dial, not a feature. At 0.48 the
   system is precise but conservative: 8 strangers rejected, 0 false accepts. A
   stricter setting would push more real students into the review queue.
4. **Privacy vs utility.** Embeddings-only storage limits breach damage but also
   removes the ability to visually audit a disputed mark; the system keeps the
   source *filename* and confidence, not the image. Aggregated analytics across
   courses are possible but out of scope. Adding manual-only students is the
   explicit opt-out: they are counted in attendance but contribute no biometric
   template, at the cost of teacher effort.
5. **Fairness.** With 5 participants the system cannot support demographic
   claims. Small faces, glasses and darker skin under poor light are the known
   risk areas; the unknown-rejection rule converts some of that risk into missed
   marks rather than misidentification, which is the safer failure for attendance.
   Course-scoped matching also stops a student appearing in the wrong register
   just because they are enrolled elsewhere.
6. **Liveness** shows the classic passive/active trade-off: LBP is ~1.5 ms and
   invisible to the user but weak on screens; blink is ~2.5 s and defeats static
   replay but is defeated by a blinking video.

---

## 7. Limitations

- 5 enrolled identities, not the required 30–50; 8 unknown faces, not 10 impostors.
- Five registers exist, but all use the same 15 test photos; they are not
  independent capture sessions across days/rooms.
- Test faces are mostly 40–70 px wide; classroom-distance performance is therefore
  optimistic compared with a 12 MP front-row-only photo.
- Spoof samples are synthetic; blink sequences are synthetic.
- No subgroup labels (glasses, cap, angle, skin tone) → no fairness breakdown.
- No authentication; the app is a single-teacher local tool.
- Greedy assignment for calibration can overstate per-face accuracy when faces
  are ambiguous.

---

## 8. Ethics, privacy, security

- Written consent is required for enrollment photos; forms are kept outside git.
- Only 128-d embeddings are stored; source photos remain in `dataset/`.
- Deletion removes templates and anonymises the student name while retaining the
  register; the action is audit-logged.
- Local-only processing: no image leaves the machine.
- Known weakness: anyone with file access can read `attendance.db`; disk
  encryption and OS accounts are assumed. Admin authentication is future work.
- Spoofing risk is reduced, not eliminated, by liveness.

---

## 9. Deployment recommendation

**Conditional pilot — not production, not the sole attendance record.**

Recommended conditions:

1. Run one course for 3 weeks with the teacher confirming every `review` mark.
2. Keep a manual fallback; attendance disputes must be resolvable without a photo.
3. Collect real print/screen/replay samples (100+) and re-run
   `evaluate_all.py` before trusting the liveness numbers.
4. Expand to 30–50 identities and at least three genuinely separate sessions.
5. Add authentication and a retention policy before any shared deployment.

Under those conditions the system already saves time and produces a clean,
exportable register; without them, the measured accuracy is too optimistic to
justify removing human oversight.

---

## 10. Team contributions (fill in)

| Member | Roll | Contribution |
|---|---|---|
| _name_ | _roll_ | dataset collection, consent, labeling |
| _name_ | _roll_ | recognition pipeline, calibration |
| _name_ | _roll_ | FastAPI backend, React UI |
| _name_ | _roll_ | evaluation, liveness, report |

Timeline: 3 weeks. Recognition and calibration in week 1–2; UI, liveness and
evaluation in week 2–3; report and demo in week 3.

---

## 11. Reproduction

```bash
pip install -r requirements.txt && npm --prefix web install
python scripts/init_db.py
python scripts/enroll.py
python scripts/evaluate_all.py
npm --prefix web run build && uvicorn server.app:app --port 8000
```

Artifacts: `runs/summary.json`, `runs/calibration.csv`, `runs/pairs.csv`,
`runs/robustness.csv`, `runs/latency.csv`, `runs/ablation.csv`,
`runs/liveness_summary.csv`, `runs/liveness_blink.csv`, `runs/{roc,det,scores}.png`.

## 12. References

1. OpenCV Zoo — YuNet face detector, `face_detection_yunet_2023mar.onnx`.
2. OpenCV Zoo — SFace face recognition, `face_recognition_sface_2021dec.onnx`.
3. Viola & Jones, "Rapid Object Detection using a Boosted Cascade of Simple
   Features", CVPR 2001 (the Haar baseline that was rejected).
4. Ahonen et al., "Face Recognition with Local Binary Patterns", ECCV 2004
   (basis for the passive texture check).
5. Assignment 4 brief, Complex Computing Problem, Bahria University, 2026.
