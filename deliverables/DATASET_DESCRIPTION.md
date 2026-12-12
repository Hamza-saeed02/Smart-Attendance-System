# Dataset description

**Assignment requirement:** 30–50 enrolled identities, 10+ enrollment images each,
3+ test sessions, 10 impostors, 100+ spoof samples, consent from everyone.

**What we actually have (honest status, also in the report, Table 5):**

| Item | Required | Actual |
|---|---|---|
| Enrolled identities | 30–50 | 7 students, 39 templates |
| Enrollment images | 10+ per person | 3–15 per student, varied pose/light |
| Test sessions | 3+ | 5 registers sharing 15 test photos |
| Impostors | 10 people | 8 unknown faces in one group photo |
| Spoof samples | 100+ | 216 synthetic print/screen/replay faces + live phone test |

## Where the data lives (local only, never committed)

- `dataset/<student_name>/*.jpg` — enrollment photos (gitignored).
- `dataset/test/*.jpg` + `dataset/test/labels.csv` — test photos from the class
  (group photos in classroom/corridor, mixed light) with ground-truth labels.
  Enrollment and test photos are disjoint.
- `runs/spoof_images/{print,screen,replay}/` — simulated attacks generated from
  the test photos (blur+JPEG for print, moiré+glare for screen, heavy JPEG for
  replay). These are simulations, not physical captures.
- `runs/liveness_samples.csv`, `runs/liveness_summary.csv` — per-sample scores.

## Ethics

- Consent form template: `deliverables/Consent_Form.docx`.
- Signed forms are kept offline by the group leader; they are not in git.
- Only embeddings (128 floats) enter the database; source photos stay in
  `dataset/` on the project laptop and are deleted at course end.
- Students who declined photos are enrolled manual-only (no template).
- No faces were scraped from social media; all participants are classmates who
  volunteered.

## Cleaning that was applied

- Duplicate enrollment photos removed (hash + visual check).
- EXIF rotation applied on read (portrait phone photos otherwise arrive
  sideways and break detection).
- Face clusters checked by eye to fix mislabeled crops.
- Enrollment photos with a face under 60 px wide are rejected.
