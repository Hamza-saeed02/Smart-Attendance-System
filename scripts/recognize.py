"""Recognise faces and record attendance.

For each detected face this computes an SFace embedding, compares it with the
stored templates using cosine similarity, and marks the best match as present
if the similarity clears the threshold. Anything below the threshold is
reported as `unknown` instead of being forced onto the nearest student.

Usage:
    python scripts/recognize.py --image dataset/test/2.jpeg
    python scripts/recognize.py --dir dataset/test --out runs/results.csv
"""

import argparse
import csv
import sqlite3
from pathlib import Path

import cv2
import numpy as np

from common import DATASET_ROOT, ROOT, create_recognizer, detect_faces, embed_face, read_image

DB_PATH = ROOT / "attendance.db"
OUT_DIR = ROOT / "runs"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def load_templates():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT s.name, t.vector FROM templates t JOIN students s ON s.id = t.student_id"
    ).fetchall()
    conn.close()
    if not rows:
        raise SystemExit("no templates in database - run scripts/enroll.py first")
    names = [r[0] for r in rows]
    vectors = np.array([np.frombuffer(r[1], dtype=np.float32) for r in rows])
    return names, vectors


def match(vector, names, vectors):
    """Best student by max cosine similarity over their templates."""
    sims = vectors @ vector
    best_per_student = {}
    for name, sim in zip(names, sims):
        if sim > best_per_student.get(name, -1.0):
            best_per_student[name] = float(sim)
    name = max(best_per_student, key=best_per_student.get)
    return name, best_per_student[name], best_per_student


def annotate(image, faces, results):
    canvas = image.copy()
    for face, (label, score) in zip(faces, results):
        x, y, w, h = [int(v) for v in face[:4]]
        colour = (0, 200, 0) if label != "unknown" else (0, 0, 255)
        cv2.rectangle(canvas, (x, y), (x + w, y + h), colour, 3)
        text = f"{label} {score:.2f}"
        cv2.putText(canvas, text, (x, max(y - 10, 22)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)
    return canvas


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="single image to process")
    parser.add_argument("--dir", help="folder of images to process")
    parser.add_argument("--threshold", type=float, default=0.48, help="cosine similarity cut-off")
    parser.add_argument("--out", help="write results to this CSV")
    args = parser.parse_args()

    if not args.image and not args.dir:
        args.dir = str(DATASET_ROOT / "test")
        print(f"no input given - using {args.dir}")

    names, vectors = load_templates()
    recognizer = create_recognizer()

    if args.image:
        paths = [Path(args.image)]
    else:
        paths = sorted(p for p in Path(args.dir).iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)

    OUT_DIR.mkdir(exist_ok=True)
    rows = []

    for path in paths:
        image = read_image(path)
        faces = detect_faces(image, score=0.85, min_size=20)
        results = []
        for face in faces:
            vector = embed_face(recognizer, image, face)
            name, score, ranking = match(vector, names, vectors)
            label = name if score >= args.threshold else "unknown"
            results.append((label, score))
            rows.append(
                {
                    "photo": path.name,
                    "label": label,
                    "best_match": name,
                    "score": f"{score:.3f}",
                    "runner_up": ", ".join(
                        f"{n}:{s:.2f}"
                        for n, s in sorted(ranking.items(), key=lambda kv: -kv[1])[1:3]
                    ),
                    "face_width": int(face[2]),
                }
            )

        seen = [label for label, _ in results if label != "unknown"]
        print(f"{path.name:38} faces={len(faces):>2}  recognised={seen}")

        annotated = annotate(image, faces, results)
        cv2.imwrite(str(OUT_DIR / f"annotated_{path.stem}.jpg"), annotated)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nresults -> {out_path}")

    print(f"annotated images -> {OUT_DIR}")


if __name__ == "__main__":
    main()
