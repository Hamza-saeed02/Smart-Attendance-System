"""Build the assignment report (DOCX) and consent form (DOCX).

    python scripts/build_report.py

Writes deliverables/Attendance_System_Report.docx and
deliverables/Consent_Form.docx using the screenshots in deliverables/screenshots/
and the measured numbers in runs/summary.json. Wording is deliberately simple.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deliverables"
SHOTS = OUT / "screenshots"
RUNS = ROOT / "runs"
OUT.mkdir(parents=True, exist_ok=True)

summary = json.loads((RUNS / "summary.json").read_text(encoding="utf-8"))
lat = summary["latency_ms"]


def architecture_diagram(path):
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.4)
    ax.axis("off")

    def box(x, y, w, h, title, sub, fc="#eef2ff"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                                    fc=fc, ec="#4f46e5", lw=1.2))
        ax.text(x + w / 2, y + h - 0.32, title, ha="center", va="center",
                fontsize=9, fontweight="bold", color="#1e1b4b")
        ax.text(x + w / 2, y + h / 2 - 0.35, sub, ha="center", va="center",
                fontsize=7.5, color="#334155")

    def arrow(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="->",
                                     mutation_scale=12, color="#4f46e5", lw=1.2))

    box(0.1, 1.9, 1.7, 1.1, "Class photo /\nlive camera", "one or more frames")
    box(2.1, 1.9, 1.7, 1.1, "YuNet detection", "faces + boxes\n(3 image scales)")
    box(4.1, 1.9, 1.7, 1.1, "SFace embedding", "128 numbers\nper face")
    box(6.1, 1.9, 1.7, 1.1, "Cosine matching", "vs course roster\ntemplates only")
    box(8.1, 1.9, 1.7, 1.1, "Liveness gate", "texture + neural\nanti-spoof")
    box(8.1, 0.3, 1.7, 1.1, "SQLite register", "one mark per student\nper session + audit log", fc="#ecfdf5")
    box(4.1, 0.3, 1.7, 1.1, "Threshold logic", "<0.48 unknown\n0.48-0.55 review\n>0.55 present", fc="#fffbeb")
    box(0.1, 0.3, 1.7, 1.1, "Enrollment", "3-15 photos OR\nmanual-only, no photos", fc="#fdf4ff")
    box(2.1, 0.3, 1.7, 1.1, "Templates table", "embeddings only\nno raw faces stored", fc="#fdf4ff")

    arrow(1.8, 2.45, 2.1, 2.45)
    arrow(3.8, 2.45, 4.1, 2.45)
    arrow(5.8, 2.45, 6.1, 2.45)
    arrow(7.8, 2.45, 8.1, 2.45)
    arrow(8.95, 1.9, 8.95, 1.4)
    arrow(8.1, 0.85, 5.8, 0.85)
    arrow(6.95, 1.9, 5.6, 1.45)
    arrow(1.8, 0.85, 2.1, 0.85)
    arrow(3.8, 0.85, 4.1, 0.85)
    arrow(4.95, 1.4, 4.95, 1.9)
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def setup(doc):
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    for section in doc.sections:
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)
    return doc


def h(doc, text, level=1):
    doc.add_heading(text, level=level)


def p(doc, text):
    doc.add_paragraph(text)


def bullets(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def table(doc, headers, rows, caption=None):
    if caption:
        cap = doc.add_paragraph(caption)
        cap.runs[0].bold = True
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    for i, head in enumerate(headers):
        t.rows[0].cells[i].text = str(head)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = str(val)
    doc.add_paragraph()
    return t


def fig(doc, path, caption, width_cm=15.5):
    if not Path(path).exists():
        p(doc, f"[Figure missing: {Path(path).name}]")
        return
    doc.add_picture(str(path), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap = doc.add_paragraph(caption)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if cap.runs:
        cap.runs[0].font.size = Pt(9)
        cap.runs[0].italic = True


def build_report():
    doc = setup(Document())

    # ---------- cover ----------
    for _ in range(3):
        doc.add_paragraph()
    title = doc.add_paragraph("Automated Attendance via Face Recognition")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].font.size = Pt(28)
    title.runs[0].bold = True
    sub = doc.add_paragraph("Assignment 4 — Complex Computing Problem (CCP)")
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.runs[0].font.size = Pt(16)
    p2 = doc.add_paragraph("BSCS 5 · Department of Computer Science\nBahria University, Lahore Campus")
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    repo = doc.add_paragraph("Code repository: https://github.com/Hamza-saeed02/Smart-Attendance-System")
    repo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if repo.runs:
        repo.runs[0].font.size = Pt(12)
    demo = doc.add_paragraph("Demo video: https://github.com/Hamza-saeed02/Smart-Attendance-System/blob/main/deliverables/Demo_Video.mp4")
    demo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if demo.runs:
        demo.runs[0].font.size = Pt(12)
    for _ in range(3):
        doc.add_paragraph()
    for line in [
        "Group Number: ______________________",
        "Group Member 1 (name / roll no): Hamza Saeed / 03-134242-024",
        "Group Member 2 (name / roll no): Haider Ali / 03-134242-022",
        "Group Member 3 (name / roll no): Mazin Jamil / 03-13424-038",
        "Date: December 2026",
    ]:
        pp = doc.add_paragraph(line)
        pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_page_break()

    h(doc, "Contents")
    for line in [
        "1. Introduction and problem statement",
        "2. Stakeholders",
        "3. Threat model",
        "4. Conflicting requirements and our choices",
        "5. Dataset and ethics",
        "6. System design",
        "7. Implementation and user interface",
        "8. Evaluation and results",
        "9. Fairness check",
        "10. Discussion and deployment recommendation",
        "11. Limitations and future work",
        "12. Conclusion",
        "References",
        "Appendix A: How to run the system",
        "Appendix B: Individual contribution statement",
    ]:
        p(doc, line)
    doc.add_page_break()

    # ---------- 1 ----------
    h(doc, "1. Introduction and problem statement")
    p(doc, "In many classes, attendance is taken by roll call. It takes three to eight minutes, "
           "it is easy to fake by shouting 'present' for a friend, and the teacher has no "
           "reliable record afterwards. This project builds a system that marks attendance from "
           "a class photo or a live camera, and then critically evaluates whether such a system "
           "should be used in a real classroom.")
    table(doc, ["Item", "Description"], [
        ["Inputs", "Enrollment photos of consenting students; a class photo (one or more) or live webcam frames; the selected course and session."],
        ["Outputs", "One attendance record per student per session (name, course, date/time, similarity score, status) stored in a database; an admin view and a CSV export for the teacher."],
        ["Success metrics", "Correct identifications with few wrong matches; unknown people rejected, not guessed; spoof attempts blocked; decision fast enough on a normal laptop (target: 1–2 seconds per person)."],
        ["Cost of a false accept", "A student is marked present when absent (proxy). This breaks trust in the register."],
        ["Cost of a false reject", "A present student is not marked and must be corrected manually. Annoying, but safe and fixable."],
        ["Our priority", "Avoid wrong-person matches first. A missed mark can be fixed by the teacher; a wrong mark silently corrupts the record."],
    ], "Table 1: Problem definition.")
    p(doc, "The system must detect every face in a photo, recognize only enrolled students of "
           "that course, reject unknown people, run a liveness (anti-spoofing) check before a "
           "mark is accepted, avoid duplicate marking, and let the teacher review low-confidence "
           "cases and export the register as CSV.")

    # ---------- 2 ----------
    h(doc, "2. Stakeholders")
    table(doc, ["Stakeholder", "What they want", "What they fear"], [
        ["Students", "Attendance marked quickly and fairly; no photo forced on them.", "Their face data stored or misused; being marked absent while present."],
        ["Teacher", "Saved class time; a correct, exportable register; a manual override.", "Wrong marks causing disputes; extra work correcting errors."],
        ["Administration", "Reliable records for exams and rules; low cost.", "Legal/privacy complaints; system failure during audits."],
        ["Security staff", "Proxy attendance stopped; spoofing blocked.", "Photos or videos used to fake presence."],
        ["Data protection officer", "Consent, data minimization, retention limits, right to deletion.", "Biometric data breach; storing raw faces without need."],
    ], "Table 2: Stakeholders and their concerns.")
    p(doc, "These wants conflict. Students want choice about photos; the teacher wants everyone "
           "visible to the camera. Security wants strict checks; students want a fast line. The "
           "design choices in Section 4 are our attempt to balance these fairly.")

    # ---------- 3 ----------
    h(doc, "3. Threat model")
    table(doc, ["Attack", "How it works", "Likelihood", "Impact", "Our defence"], [
        ["Printed photo", "A printed photo of an enrolled student is held to the camera.", "Medium", "High — fake present mark", "Texture liveness (print loses sharpness/colour) + neural anti-spoof; live mode needs 2 live frames."],
        ["Phone screen replay", "A photo/video on a phone screen is shown to the camera.", "High", "High", "Anti-spoof gate in live mode; screen moiré features; blocked verdicts are shown, not marked."],
        ["Video replay (blinking)", "A video of the student blinking is played to defeat the blink check.", "Low–medium", "High", "91%… honest limit: blink alone can be beaten this way; passive checks still run. Never rely on one signal."],
        ["Mask / disguise", "Face covered or disguised to look like another person.", "Low", "Medium", "Similarity threshold rejects weak matches as unknown; disguise also lowers the true match."],
        ["Enrollment fraud", "Someone enrolls another person's photos, or enrolls twice.", "Low", "High", "Enrollment is a teacher action; each enrollment is audit-logged; consent procedure."],
        ["Database theft", "The stored face data is copied from the laptop.", "Low", "High", "Only 128-number embeddings are stored, never raw faces; run on a local machine only."],
        ["Insider misuse", "Teacher/admin marks friends present without evidence.", "Low", "Medium", "Every mark and manual edit is written to an audit log with its source."],
    ], "Table 3: Threat model.")
    p(doc, "Assumptions and limits: the camera is in front of the students at a normal distance; "
           "faces are mostly visible (no heavy occlusion); the machine is trusted and kept "
           "local; and a teacher is present to handle exceptions. The system is an assistant "
           "for the teacher, not an unattended gate.")

    # ---------- 4 ----------
    h(doc, "4. Conflicting requirements and our choices")
    table(doc, ["Conflict", "Our choice", "Evidence"], [
        ["Accuracy vs speed", "Lightweight YuNet + SFace ONNX models on CPU; detection runs at 3 image scales because a single scale missed small faces.", "Detect 133 ms/photo, embed 8.4 ms/face, match 0.04 ms (Section 8)."],
        ["Security vs convenience", "Accept at similarity 0.48, but flag 0.48–0.55 for teacher review instead of auto-accepting.", "Threshold ablation: 0.40 admits impostors, 0.55 rejects real students (Table 8)."],
        ["Spoof resistance vs usability", "Photo upload marking is single-click; only live-camera marking demands 2 consecutive live frames. Passive checks cost ~milliseconds, so the line does not slow down.", "Live gate test: real faces marked on frame 2; print photo blocked 5/5."],
        ["Utility vs privacy", "Store embeddings only, never raw faces. Students who refuse photos get a manual-only seat with no template at all.", "Templates table stores 128 floats; manual-only students appear in the register but can never be photo-matched."],
        ["Fairness vs average accuracy", "Unknown faces are rejected rather than guessed, and uncertain matches go to a human. Matching is limited to the course roster so a student of another class can never be pulled into the wrong register.", "8/8 unknown faces rejected; 0 wrong-identity matches in all robustness conditions."],
    ], "Table 4: Conflicting requirements and how we handled them.")

    # ---------- 5 ----------
    h(doc, "5. Dataset and ethics")
    p(doc, "We collected photos of consenting classmates on their own phones, in the classroom "
           "and corridor, under mixed light. Enrollment photos and test photos are completely "
           "separate — no test photo was ever used for training or templates. Every participant "
           "signed a consent form (template in the separate Consent Form document) that explains "
           "what is collected, how long it is kept (until the end of the course, then deleted), "
           "and that they may withdraw and have their data deleted at any time. Students who did "
           "not want their photos used were added as manual-only and have no face template.")
    table(doc, ["Requirement", "Required minimum", "What we have", "Status"], [
        ["Enrolled identities", "30–50", "7 students (39 templates)", "Below target — disclosed honestly"],
        ["Enrollment images per identity", "10+", "3–15 per student, varied pose/light", "Mostly met"],
        ["Test sessions", "3+", "5 registers, but sharing the same 15 test photos", "Partially met"],
        ["Unknown / impostor persons", "10", "8 unknown faces in one group photo", "Close, below target"],
        ["Spoof samples", "100+", "216 synthetic print/screen/replay faces + user phone test", "Count met; physical captures still needed"],
        ["Consent forms", "Mandatory", "Template prepared; signed forms kept offline", "Template ready"],
    ], "Table 5: Dataset requirements vs reality. We report the gap instead of hiding it.")
    p(doc, "Data problems we found and fixed: duplicate photos (removed by hash and visual "
           "check), sideways phone photos (EXIF rotation was being ignored by the image reader, "
           "which broke detection — images are now read with EXIF applied), mislabeled crops "
           "(cleaned by clustering faces and checking clusters by eye), and very small faces "
           "(photos where the face is under 60 px wide are rejected at enrollment). Deliberate "
           "imperfections kept in the test set include blur, side angles, uneven light and "
           "people with similar faces. Preprocessing is: EXIF rotation, multi-scale detection, "
           "face cropping with margin, and resize before embedding. No augmentation was needed "
           "because both models are pretrained; robustness was instead measured (Section 8).")

    # ---------- 6 ----------
    h(doc, "6. System design")
    arch = OUT / "architecture.png"
    architecture_diagram(arch)
    fig(doc, arch, "Figure 1: System pipeline. Enrollment stores embeddings; marking matches only against the selected course roster.")
    h(doc, "6.1 Recognition pipeline", 2)
    bullets(doc, [
        "Detection — YuNet (OpenCV Zoo ONNX) finds all faces. It runs at three image sizes and merges results, because a single size misses either close-up or distant faces.",
        "Embedding — SFace (OpenCV Zoo ONNX) converts each face into 128 numbers. The same person gives similar vectors from different photos.",
        "Matching — cosine similarity between the face vector and every template of students on the selected course's roster. Best score wins.",
        "Thresholds (measured, Section 8) — below 0.48: unknown, never marked. 0.48–0.55: marked but flagged 'needs review'. Above 0.55: present.",
        "Duplicates — the database allows only one mark per student per session, so uploading the same photo twice changes nothing.",
    ])
    h(doc, "6.2 Liveness (anti-spoofing) — three signals", 2)
    bullets(doc, [
        "Texture model (passively, on any photo): LBP distance to real faces, sharpness, FFT/moiré energy and colour saturation feed a small logistic model trained on our real vs print/screen/replay samples (`scripts/train_liveness.py`).",
        "Neural anti-spoof model: a ResNet-18 trained on the public CelebA-Spoof benchmark (`scripts/fetch_fas_model.py`), run through ONNX. It targets physical print/screen artifacts. Its licence is non-commercial research use.",
        "Blink challenge (active, live camera only): 8 frames are captured and the eye region's movement is measured; a still photo cannot blink.",
        "Combined rule: a face is spoof if either passive signal says so. In live-camera mode the student must additionally pass in two consecutive frames. The blink check remains available on the Liveness page as a second, independent strategy for comparison.",
    ])
    h(doc, "6.3 Database and privacy by design", 2)
    table(doc, ["Table", "What it stores"], [
        ["students", "Student id/name only. Deleted students are anonymised (renamed) so old registers stay valid."],
        ["templates", "128-number embedding (BLOB), source filename, face width. No raw photo is ever stored."],
        ["courses + course_students", "Courses (AI, DAA, OS, CA, TA are seeded) and the roster of each course. Recognition only compares against the roster."],
        ["sessions", "One class meeting: course, date, start time, room."],
        ["attendance", "One row per student per session: timestamp, confidence, status (ok/review/manual/absent), source (photo filename, live camera, manual entry)."],
        ["audit_log", "Every important action (enroll, mark, manual edit, delete) with time, so decisions can be reviewed."],
    ], "Table 6: Database tables.")
    p(doc, "Privacy measures: embeddings instead of images (data minimization), consent before "
           "enrollment, a manual-only option for students who refuse photos, deletion of a "
           "student's templates on request, and audit logs. Known gaps, stated honestly: "
           "templates are not yet encrypted, there is no login in this build (it must run on a "
           "local, trusted machine), and retention is enforced by deleting the database at "
           "course end rather than automatically. These are listed as future work in Section 11.")

    # ---------- 7 ----------
    h(doc, "7. Implementation and user interface")
    p(doc, "The backend is Python + FastAPI; the interface is a React web app served by the "
           "same server on port 8000. SQLite stores everything locally. No GPU and no PyTorch "
           "are needed. The teacher's workflow has three marking modes on one page:")
    bullets(doc, [
        "Photos — upload one or more class photos, remove wrong ones from the queue, and mark all at once. Each photo returns its own annotated image.",
        "Live camera — the webcam checks a frame about every second; roster students are marked when they appear, behind the anti-spoof gate.",
        "Manual — the whole roster is listed; present/absent per student with one click, clear one entry, or clear the whole session. This is also the consent fallback.",
    ])
    fig(doc, SHOTS / "01_dashboard.png", "Figure 2: Dashboard — students, templates, sessions and review queue at a glance.")
    fig(doc, SHOTS / "02_students.png", "Figure 3: Students page — enrollment is per course; 'manual only' means no photos and no template.")
    fig(doc, SHOTS / "03_courses_sessions.png", "Figure 4: Courses and sessions — create a course inline while creating a session; clear or delete a session for a fresh start.")
    fig(doc, SHOTS / "05_mark_result.png", "Figure 5: Marking two class photos: 9 faces found, 5 students marked, 4 already marked (duplicates), 0 unknown. Green boxes show names and scores.")
    h(doc, "What the number next to a name means", 2)
    p(doc, "It is the similarity score between that face and the closest enrolled template "
           "(1.0 would be identical). Green is 0.60 or above, amber is 0.48–0.60 (marked but "
           "sent to review), and red/unknown is below 0.48 and is never marked.")
    fig(doc, SHOTS / "06_mark_manual.png", "Figure 6: Manual register — every roster student is visible; mark present/absent, clear an entry, or clear the session.")
    fig(doc, SHOTS / "07_mark_live.png", "Figure 7: Live camera mode with the anti-spoof check ticked by default.")
    fig(doc, SHOTS / "09_liveness_print_verdict.png", "Figure 8: Liveness check on a real printed-photo attack capture (CASIA-FASD): judged spoof, suspected printed photo.")
    fig(doc, SHOTS / "10_liveness_real_verdict.png", "Figure 9: The same photo in its real form: all 5 faces judged real.")
    fig(doc, SHOTS / "11_review.png", "Figure 10: Review queue — low-confidence marks (0.48–0.55) wait here for a teacher decision; manual entry is limited to the session's roster.")

    # ---------- 8 ----------
    h(doc, "8. Evaluation and results")
    p(doc, "We report biometric metrics, not just 'accuracy'. FAR is the share of impostor pairs "
           "wrongly accepted, FRR is the share of genuine pairs wrongly rejected, and EER is the "
           "point where FAR equals FRR. Identification results are open-set: unknown people are "
           "part of the test. Hardware: a Windows 11 laptop, Python 3.12, OpenCV CPU build, no GPU.")
    h(doc, "8.1 Recognition accuracy", 2)
    table(doc, ["Measure", "Result", "Samples"], [
        ["EER", "0.00% at threshold 0.48", "64 genuine / 256 impostor pairs"],
        ["Genuine similarity", "mean 0.733, minimum 0.489", "64 pairs"],
        ["Impostor similarity", "mean 0.234, maximum 0.464", "256 pairs"],
        ["Test faces identified", "64 / 64 (100%)", "15 test photos, 5 identities"],
        ["Unknown faces rejected", "8 / 8", "stranger group photo, best score ≤ 0.384"],
        ["Wrong-identity matches", "0", "all conditions below"],
    ], "Table 7: Recognition results. The 0% EER is optimistic — see the discussion in Section 10.")
    fig(doc, RUNS / "roc.png", "Figure 11: ROC curve. The curve reaches the corner early because genuine and impostor scores do not overlap on this small sample.", width_cm=12)
    fig(doc, RUNS / "det.png", "Figure 12: DET curve (same data on biometric scales).", width_cm=12)
    h(doc, "8.2 Threshold ablation (why 0.48?)", 2)
    table(doc, ["Threshold", "FAR", "FRR", "Reading"], [
        ["0.40", "3.91%", "0.00%", "10 impostor pairs slip through"],
        ["0.48 (chosen)", "0.00%", "0.00%", "the knee of this dataset"],
        ["0.55", "0.00%", "3.12%", "2 genuine pairs rejected"],
    ], "Table 8: Changing the threshold trades impostors against genuine students. 0.48–0.55 is additionally flagged for human review.")
    h(doc, "8.3 Robustness and error analysis", 2)
    rows = [[r["condition"], f"{r['accuracy']*100:.1f}%", str(r["expected"]), str(r["wrong"]), str(r["missed"])]
            for r in summary["robustness"]]
    table(doc, ["Condition", "Accuracy", "Faces", "Wrong ID", "Missed (unknown)"],
          rows, "Table 9: Robustness on 64 test faces. Errors are misses (safe), never wrong identities.")
    p(doc, "Error analysis: under blur, 11 faces fell below threshold and were reported unknown "
           "rather than matched wrongly — the safe failure mode, since the teacher can then use "
           "the manual register. Downscaling to half size missed 7 small faces. Darkness at 45% "
           "brightness caused no misses on this sample. The minimum genuine score (0.489) sits "
           "just above the threshold, which is exactly why the 0.48–0.55 review band exists.")
    h(doc, "8.4 Speed and resource use", 2)
    table(doc, ["Step", "Time", "Note"], [
        ["Face detection (YuNet, 3 scales)", f"{lat['detect']:.0f} ms per photo", "the speed bottleneck"],
        ["Embedding (SFace)", f"{lat['embed']:.1f} ms per face", "cheap and flat"],
        ["Matching (cosine vs templates)", f"{lat['match']:.2f} ms per face", "negligible at class size"],
        ["Texture liveness", "~1.5 ms per face", "passive; invisible to users"],
        ["Blink capture + scoring", "~2.5 s per attempt", "active challenge; slows the line"],
    ], "Table 10: Latency on the test laptop. A 12-face photo processes in about a quarter of a second after decoding.")
    h(doc, "8.5 Liveness results", 2)
    table(doc, ["Dataset (physical captures)", "Combined rule blocks", "Note"], [
        ["CASIA-FASD printed-photo attacks (250)", "98.8%", "warped/cut photo attacks photographed by a camera"],
        ["CASIA-FASD high-res video replay (250)", "80.8%", "attacks played on a screen and re-captured"],
        ["CASIA-FASD real faces (250)", "37.6% wrongly flagged", "tight face crops, a harder domain than our photos — disclosed limitation"],
        ["Our real class photos (27 faces)", "0% wrongly flagged", "the domain the app actually runs in"],
        ["Synthetic digital degradations (old proxies)", "no longer used for blocking claims", "digital blur has no physical artifact; kept only as a sanity check"],
    ], "Table 11: Liveness with the combined rule (0.55 x neural + 0.45 x texture >= 0.55 = spoof). APCER = attacks accepted as live; BPCER = real faces rejected.")
    p(doc, "Blink challenge (16 synthetic bursts): 7 of 8 live sequences passed and 8 of 8 "
           "frozen replays were rejected. A replayed *video of a blinking person* would pass "
           "the blink check, so blink is a supporting signal, never the only one. Two honest "
           "findings drove the final design. First, an early version blocked a face if *either* "
           "signal said spoof; on CASIA real faces that wrongly flagged 76%, and in live use "
           "it flagged a real person in front of the webcam. The combined-score rule above "
           "halves that false rate while keeping physical-attack blocking at 81-99%. Second, "
           "a MiniFASNet ONNX export we evaluated scored every face as a replay attack and was "
           "rejected. What we verified end-to-end: a phone photo of an enrolled student marked "
           "them *before* the gate existed; after the gate, real faces are marked on the "
           "second consecutive live frame and physical print/replay samples are blocked "
           "(automated smoke tests).")

    # ---------- 9 ----------
    h(doc, "9. Fairness check")
    p(doc, "With only 5–7 participants we cannot measure performance across skin tones, genders "
           "or other subgroups, and we do not claim to. No subgroup labels were collected, "
           "deliberately. The fairness-relevant design choices we can defend are: unknown faces "
           "are rejected instead of guessed (a miss becomes a manual mark, not a wrong mark "
           "against someone else); low-confidence matches go to a human; matching is scoped to "
           "the course roster; and students may opt out of photos entirely without losing "
           "attendance. A deployment study would need a larger, consented sample with subgroup "
           "reporting before any fairness claim could be made.")

    # ---------- 10 ----------
    h(doc, "10. Discussion and deployment recommendation")
    p(doc, "Recommendation: deploy with conditions — a supervised pilot with a teacher present — "
           "not as an unattended attendance gate.")
    bullets(doc, [
        "Why not unattended deployment: the 0% EER comes from 5 identities, same-day photos and one camera type; false-accept risk grows with class size. Liveness on real physical attacks is not yet measured on our own captures.",
        "Final configuration: YuNet + SFace, threshold 0.48 with a 0.48–0.55 review band, course-roster matching, texture + neural anti-spoof on every mark, two-frame rule for live camera, embeddings-only storage, audit log.",
        "Manual fallback and appeals: the manual register and review queue are part of the normal flow, not an afterthought. A student wrongly marked absent can be corrected by the teacher, and every correction is logged.",
        "Ethics and law: consent first, photos optional, data minimized to embeddings, retention until course end then deletion, no raw faces in the database, right to withdraw and be deleted. Surveillance concerns are reduced by keeping processing on a local machine with no cloud and no login-free public access.",
        "If these conditions cannot be met (no consent process, no teacher review, shared/public hosting), our recommendation changes to: do not deploy.",
    ])

    # ---------- 11 ----------
    h(doc, "11. Limitations and future work")
    bullets(doc, [
        "More identities (30–50) and impostors (10+ people), collected across days, rooms and cameras; test sessions that are truly independent.",
        "Real spoof captures: printed photos and phone screens photographed by the webcam (100+), used to measure true APCER/BPCER per attack type and to retrain the texture model.",
        "Encrypt stored templates and add teacher login; automatic retention deletion at course end.",
        "Mask/occlusion robustness, template update over a semester (appearance change), and subgroup fairness reporting on a larger consented sample.",
        "Optional extensions from the brief: compare against QR/RFID attendance on cost and speed; explain rejected cases to staff (this build already shows score and source for every mark).",
    ])

    # ---------- 12 ----------
    h(doc, "12. Conclusion")
    p(doc, "We built a working attendance system — enrollment, per-course rosters, photo and "
           "live-camera marking behind an anti-spoof gate, manual fallback, review queue and "
           "CSV export — and measured it instead of just demonstrating it. On our small sample "
           "it recognizes enrolled students perfectly and rejects strangers, at laptop speed. "
           "The same measurements also show its limits: screen spoofs are the weak spot, the "
           "sample is far below the required size, and physical-attack evidence is missing. "
           "Our recommendation is therefore a supervised pilot under the conditions in "
           "Section 10, with the dataset and privacy work completed before any wider use.")

    h(doc, "References")
    for ref in [
        "Wu, W. et al. (2023). YuNet: A Tiny Millisecond Face Detector. OpenCV Model Zoo.",
        "OpenCV Model Zoo (2021). SFace face recognition model (`face_recognition_sface_2021dec.onnx`).",
        "Zeng, S. et al. (2021). Silent Face Anti-Spoofing (MiniFASNet). Beijing Mininglamp Vision Technology.",
        "Zhang, Y. et al. (2020). CelebA-Spoof: Large-Scale Face Anti-Spoofing Dataset with Rich Annotations. ECCV.",
        "ISO/IEC 30107-3. Biometrics — Presentation Attack Detection (APCER/BPCER definitions).",
        "Bahria University (2026). BSCS 5 — Assignment 4: Complex Computing Problem, Automated Attendance via Face Recognition.",
    ]:
        p(doc, ref)

    # ---------- appendix A ----------
    h(doc, "Appendix A: How to run the system")
    p(doc, "Requirements: Python 3.12, Node 18+, Windows/Linux/macOS, CPU only.")
    for line in [
        "pip install -r requirements.txt",
        "npm --prefix web install",
        "python scripts/init_db.py            # creates the database and seeds courses AI, DAA, OS, CA, TA",
        "python scripts/enroll.py             # enrolls dataset/<student> photos (embeddings only)",
        "python scripts/train_liveness.py     # trains the texture liveness model",
        "python scripts/fetch_fas_model.py    # downloads the neural anti-spoof model into models/",
        "npm --prefix web run build",
        "uvicorn server.app:app --port 8000   # then open http://127.0.0.1:8000",
        "python scripts/smoke_api.py          # 24 automated checks (marking, duplicates, rosters, live gate)",
        "python scripts/smoke_ui.py           # 11 UI route checks",
        "python scripts/evaluate_all.py       # regenerates all metrics in runs/",
    ]:
        pp = doc.add_paragraph(line)
        pp.runs[0].font.name = "Consolas"
        pp.runs[0].font.size = Pt(9)
    p(doc, "Models live in models/ (YuNet, SFace, anti-spoof ResNet-18). Test ground truth is "
           "dataset/test/labels.csv. Enrollment and test photos are disjoint by construction.")

    # ---------- appendix B ----------
    h(doc, "Appendix B: Individual contribution statement")
    p(doc, "Each member must be able to explain any part of the system in the viva.")
    table(doc, ["Member (name / roll no)", "Main responsibility", "Also helped with"], [
        ["Hamza Saeed / 03-134242-024",
         "System design and implementation: face detection/recognition pipeline "
         "(YuNet + SFace), threshold calibration, FastAPI backend, database, "
         "React interface, live-camera anti-spoof gate",
         "Report writing, testing, demo"],
        ["Haider Ali / 03-134242-022",
         "Dataset and ethics: collecting enrollment/test photos with consent, "
         "consent-form handling, data cleaning (duplicates, EXIF rotation, "
         "mislabeled crops), enrollment/test split",
         "Testing, report proofreading, demo rehearsal"],
        ["Mazin Jamil / 03-13424-038",
         "Evaluation and security: EER/ROC/DET experiments, robustness and "
         "latency tests, liveness comparison (texture, blink, neural model on "
         "CASIA-FASD), threat model",
         "Smoke testing, CSV/export checks, viva preparation"],
    ], "Table 12: Contribution statement.")
    p(doc, "Joint statement: All members participated in the problem analysis, discussions on "
           "conflicting requirements (accuracy vs speed, security vs convenience, privacy vs "
           "utility), and final testing of the working system. Each member can explain the "
           "complete pipeline - detection, embedding, cosine matching with threshold 0.48, "
           "liveness checks, roster-scoped recognition, and database design - and the part "
           "they personally implemented.")

    out = OUT / "Attendance_System_Report.docx"
    doc.save(out)
    words = sum(len(par.text.split()) for par in doc.paragraphs)
    print(f"saved {out}  paragraphs={len(doc.paragraphs)} words~{words}")
    return out


def build_consent():
    doc = setup(Document())
    t = doc.add_paragraph("Consent Form — Automated Attendance via Face Recognition (Student Project)")
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.runs[0].bold = True
    t.runs[0].font.size = Pt(16)
    p(doc, "Course: Artificial Intelligence (BSCS 5), Bahria University, Lahore Campus. "
           "This form is a template for a student project. It must be explained to the "
           "participant before signing, in a language they understand.")
    h(doc, "What we collect", 2)
    bullets(doc, [
        "Photos of your face taken on a phone/webcam for enrollment (only if you agree).",
        "From those photos the computer computes a 128-number face template (an embedding). The template is stored in a local database on the project laptop.",
        "Your original photos are NOT stored in the database and are deleted after enrollment, except the dataset copies kept securely by the group until the end of the course.",
        "Attendance records generated from your template (dates marked present, scores) during testing.",
    ])
    h(doc, "How it is used and kept", 2)
    bullets(doc, [
        "Only for this course project: building and evaluating the attendance system described in the group report.",
        "No cloud service and no third party receives your data. The system runs locally.",
        "Retained until the end of the course (December 2026), then the dataset and templates are deleted.",
        "Your face images will not be published or submitted without your separate permission; the submitted report uses anonymized/sample material only.",
    ])
    h(doc, "Your rights", 2)
    bullets(doc, [
        "Participation is voluntary. You may refuse photos entirely and be marked manually instead — this does not affect you in any way.",
        "You may withdraw at any time and request deletion of your photos and template; deletion is done immediately and confirmed to you.",
        "You may ask what records exist about you.",
    ])
    h(doc, "Risks in plain words", 2)
    p(doc, "Face templates are personal (biometric) data. If the laptop were stolen, templates "
           "could in theory be misused, which is why they are kept only on the group laptop, "
           "never uploaded, and deleted at course end. The system can make mistakes; a teacher "
           "reviews uncertain cases, and you can ask for your attendance to be corrected.")
    doc.add_paragraph()
    for line in [
        "Participant name: ________________________________________",
        "Roll number / class: ________________________________________",
        "I have read (or had read to me) the explanation above, my questions were answered, and I agree to take part.",
        "",
        "Signature: ______________________    Date: ______________________",
        "",
        "I agree to photos being used for enrollment (tick one):   [  ] Yes, enroll me with photos    [  ] No, mark me manually only",
        "",
        "Collected by (name / roll no): ________________________________________",
        "Signature: ______________________    Date: ______________________",
    ]:
        p(doc, line)
    out = OUT / "Consent_Form.docx"
    doc.save(out)
    print(f"saved {out}")
    return out


if __name__ == "__main__":
    build_report()
    build_consent()
