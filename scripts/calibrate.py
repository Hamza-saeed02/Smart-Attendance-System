"""Calibrate the recognition threshold and report FAR / FRR / EER.

Method
------
Enrollment templates come from dataset/<student>; evaluation faces come from
dataset/test. The two sets share no files, so scores are genuine verification
scores, not memorised ones.

Because labels.csv records *which students are in each photo* rather than which
face is whose, per-face identity is recovered by greedy assignment: for each
student in the label set, the best-scoring still-unclaimed face is taken.
Faces left over are treated as unknown (impostors).

For every evaluation face we then record:
    genuine score  = similarity to the assigned student's templates
    impostor score = similarity to every other student's templates

Sweeping the threshold over those scores gives FAR (impostors accepted),
FRR (genuines rejected), and EER (where the two are equal).

Usage:
    python scripts/calibrate.py
"""

import csv
import sqlite3
from pathlib import Path

import numpy as np

from common import ROOT, create_recognizer, detect_faces, embed_face, read_image

DB_PATH = ROOT / "attendance.db"
TEST_DIR = ROOT / "dataset" / "test"
LABELS = TEST_DIR / "labels.csv"
OUT_DIR = ROOT / "runs"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def load_templates():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT s.name, t.vector FROM templates t JOIN students s ON s.id = t.student_id"
    ).fetchall()
    conn.close()
    names = [r[0] for r in rows]
    vectors = np.array([np.frombuffer(r[1], dtype=np.float32) for r in rows])
    students = sorted(set(names))
    per_student = {s: vectors[[i for i, n in enumerate(names) if n == s]] for s in students}
    return students, per_student


def load_labels():
    out = {}
    with LABELS.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            present = {
                name.strip()
                for name in (row["present_identities"] or "").split(",")
                if name.strip() and name.strip() != "unknown"
            }
            out[Path(row["file"]).stem] = present
    return out


def score_matrix(vector, per_student):
    """Max cosine similarity from this face to each student's templates."""
    return {name: float((templates @ vector).max()) for name, templates in per_student.items()}


def main():
    students, per_student = load_templates()
    labels = load_labels()
    recognizer = create_recognizer()

    genuine, impostor, unknown_scores = [], [], []
    detail = []

    for photo in sorted(p for p in TEST_DIR.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES):
        present = labels.get(photo.stem, set())
        if not present:
            continue
        image = read_image(photo)
        faces = detect_faces(image, score=0.85, min_size=20)
        vectors = [embed_face(recognizer, image, face) for face in faces]
        matrix = [score_matrix(v, per_student) for v in vectors]

        claimed = set()
        for student in sorted(present):
            best_face, best_score = None, -1.0
            for index in range(len(vectors)):
                if index in claimed:
                    continue
                value = matrix[index][student]
                if value > best_score:
                    best_face, best_score = index, value
            if best_face is None:
                continue
            claimed.add(best_face)
            genuine.append(best_score)
            detail.append((photo.stem, student, best_score, True))
            for other, value in matrix[best_face].items():
                if other != student:
                    impostor.append(value)

        for index in range(len(vectors)):
            if index in claimed:
                continue
            best = max(matrix[index].values())
            unknown_scores.append(best)
            detail.append((photo.stem, "unknown", best, False))

    genuine = np.array(genuine)
    impostor = np.array(impostor)
    unknown_scores = np.array(unknown_scores)

    print(f"genuine pairs:  {len(genuine):>5}   mean {genuine.mean():.3f}  min {genuine.min():.3f}")
    print(f"impostor pairs: {len(impostor):>5}   mean {impostor.mean():.3f}  max {impostor.max():.3f}")
    print(f"unknown faces:  {len(unknown_scores):>5}   mean {unknown_scores.mean():.3f}  max {unknown_scores.max():.3f}\n")

    thresholds = np.round(np.arange(0.0, 0.96, 0.02), 2)
    rows = []
    for t in thresholds:
        far = float((impostor >= t).mean()) if len(impostor) else 0.0
        frr = float((genuine < t).mean()) if len(genuine) else 0.0
        rows.append({"threshold": t, "FAR": far, "FRR": frr, "TAR": 1 - frr})

    best = min(rows, key=lambda r: abs(r["FAR"] - r["FRR"]))
    eer = (best["FAR"] + best["FRR"]) / 2

    print(f"{'thr':>5} {'FAR':>7} {'FRR':>7} {'TAR':>7}")
    for row in rows:
        if row["threshold"] % 0.1 < 1e-9 or row is best:
            print(f"{row['threshold']:>5.2f} {row['FAR']:>7.2f} {row['FRR']:>7.2f} {row['TAR']:>7.2f}")

    print(f"\nEER {eer:.2%} at threshold {best['threshold']:.2f}")

    OUT_DIR.mkdir(exist_ok=True)
    with (OUT_DIR / "calibration.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["threshold", "FAR", "FRR", "TAR"])
        writer.writeheader()
        writer.writerows(rows)
    with (OUT_DIR / "scores.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["photo", "identity", "score", "genuine"])
        writer.writerows(detail)
    with (OUT_DIR / "pairs.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["score", "pair"])
        writer.writerows((f"{s:.4f}", "genuine") for s in genuine)
        writer.writerows((f"{s:.4f}", "impostor") for s in impostor)

    print(f"curves -> {OUT_DIR / 'calibration.csv'}")
    print(f"scores -> {OUT_DIR / 'scores.csv'}")


if __name__ == "__main__":
    main()
