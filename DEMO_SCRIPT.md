# DEMO SCRIPT — 10 minutes

Before you start (5 minutes earlier):

```bash
cd "Smart Attendace System"
npm --prefix web run build
uvicorn server.app:app --port 8000
```

Open <http://127.0.0.1:8000>. Keep a terminal in `scripts/` for fallbacks.
Have ready: `dataset/test/IMG-20261210-WA0015.jpg` (5 students),
`IMG-20261210-WA0020.jpg` (4 of the same students) and
`IMG-20261210-WA0034.jpg` (strangers), a phone with a photo of a face, and the
permission to use the webcam.

---

## 0:00 — What it is (30 s)

> "Attendance from one class photo. Detection is YuNet, recognition is SFace,
> both pretrained ONNX models running on CPU. No PyTorch, no cloud, photos never
> stored — only 128-number embeddings."

## 0:30 — Dashboard (45 s)

Point at the counters: 5 students, 34 templates, sessions, review queue.
Say: "Every session is a separate register; the sidebar shows the backend is
connected."

## 1:15 — Students (45 s)

Open **Students**. Show the table, the per-course chips and template counts. Do
**not** delete a real student.
Say: "Enrollment takes 3–15 photos and is tied to a course. Photos are optional:
a student who does not want their picture used is added manual-only, gets no
template, and is marked by hand. The Add to course menu puts an existing student
on another course's roster."
Point at **Courses & sessions**: "Each course has its own roster. Recognition only
compares faces from the selected course, so someone from another class is
reported as unknown here."

## 2:00 — Mark a class photo (2 min)

1. Open **Mark attendance**.
2. Pick the newest `AI` session (or create one first on Courses & sessions).
3. Drag **both** `IMG-20261210-WA0015.jpg` and `IMG-20261210-WA0020.jpg` into the
   upload zone (multiple files are queued; the X removes a wrong one).
4. Press **Mark 2 photos**.
5. While it processes: "detection runs at three image scales, then each face
   becomes a 128-d vector and is compared by cosine similarity. The second photo
   re-shows four of the same students, so they come back as duplicates."

Expected: 9 faces over 2 photos, 5 marked, 4 already marked, 0 unknown; a chip
per photo to switch the annotated image; table with confidence badges. Read one
badge aloud ("0.958 — green").

Then switch to **Manual**. Say: "The whole roster is listed. Present and Absent
write a register entry; the bin clears one entry; Clear entries starts the session
fresh. Add student to this class works with or without photos." Click one Absent
and one Present, then clear that one entry. Do not clear the whole session before
the CSV demo.

## 4:00 — Duplicate protection (30 s)

Upload the same photo again → **0 marked, 5 already marked**.
Say: "One mark per student per session; the button does nothing twice."

## 4:30 — Strangers are not guessed (1 min)

Upload `IMG-20261210-WA0034.jpg` → **12 faces, 0 marked, 8 unknown**.
Say: "Scores below 0.48 are reported as unknown. This is the safer failure: we
miss a student rather than mark the wrong one. The teacher can add them manually."

## 5:30 — Review queue (1 min)

Open **Review**. Show the amber `review` entries (0.48–0.55 band).
Accept one, show the toast. Then use **Manual entry**: pick the session and a
student (only that course's roster is listed), press **Mark present**.
Say: "Every review decision and manual mark is written to the audit log."

## 6:30 — Evaluation (1 min)

Open **Evaluation**. Show EER 0.00% at 0.48, 64 genuine / 256 impostor pairs, the
ROC/DET/score plots. Drag the threshold slider to 0.40 and 0.55.
Say: "0.40 accepts 3.9% of impostors; 0.55 rejects 3.1% of genuine pairs. 0.48 is
the operating point. With only five identities, 0% EER is an upper bound."

## 7:30 — Liveness passive (1 min)

Open **Liveness**. Upload a normal face photo → **Live**.
Then hold a phone showing a face photo in front of the webcam and upload a
screenshot of that screen (or use `runs/spoof_images/screen/*.jpg`) → likely
**spoof**.
Say honestly: "Texture check catches prints and blur, but our synthetic screen
proxies mostly pass — the measured APCER for screens is 93%. That is why there is
a second strategy."

## 8:30 — Blink challenge (1 min)

Press **Start camera**, face the camera, press **Capture & check**.
Blink once during the 8-frame capture → **Live**. Then show a paused video or a
still photo for the second capture → **Spoof**.
Say: "Static replay has no eye-band motion, so the peak/median ratio stays flat."

## 9:30 — Export and close (30 s)

Back on **Mark** or **Review**, press **CSV**. Open the file.
Say: "Columns: student, course, session, timestamp, confidence, status, source."

Close:

> "What works today: enrollment, marking, duplicate protection, unknown rejection,
> review, CSV, two liveness strategies. What is missing for deployment: 30–50
> identities, real spoof captures, and admin authentication. Recommendation:
> a supervised pilot, not unattended attendance."

---

## Fallbacks

| Problem | Do this |
|---|---|
| Browser camera denied | Use the **upload frames** option with 8 frames from `runs/spoof_images/` (all spoof) |
| Liveness page errors 501 | Restart uvicorn — `scripts/liveness.py` is imported at request time |
| Mark fails with "no face photos enrolled in this course" | Add students to that course on Students, or mark manually |
| UI is stale after code edits | `npm --prefix web run build`, restart uvicorn |
| Port 8000 busy | `uvicorn server.app:app --port 8001` and open that port |
| Demo photo already marked | Create a new session on Courses & sessions, then mark |

## Questions to expect

- **Why not YOLO?** Better on tiny faces, slower, no landmarks; kept as an
  optional ablation, not used for reported numbers.
- **Why 0.48?** EER knee on 64 genuine / 256 impostor pairs; review band above it.
- **What if someone shows a video of a blinking friend?** Blink passes; that is a
  documented limitation, which is why liveness is a signal, not a guarantee.
- **Where are the images stored?** Nowhere in the DB. `dataset/` on disk, excluded
  from git.
