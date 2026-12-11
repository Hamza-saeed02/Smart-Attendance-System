"""Audit enrollment images before building the face database.

For every image in dataset/<person>/ this reports how many faces YuNet finds
and how wide they are. Enrollment wants exactly one face per image, at least
~80 px wide.

Usage:
    python scripts/audit_enrollment.py
"""

import csv
from pathlib import Path

import cv2

from common import ROOT, detect_faces, read_image

DATASET = ROOT / "dataset"
SKIP = {"test", "_crops", "_clusters", "_duplicates"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
MIN_GOOD = 80


def main():
    rows = []
    people = sorted(p for p in DATASET.iterdir() if p.is_dir() and p.name not in SKIP)

    for person in people:
        images = sorted(f for f in person.iterdir() if f.suffix.lower() in IMAGE_SUFFIXES)
        single_ok, single_small, multi, noface = [], [], [], []
        for image_path in images:
            image = read_image(image_path)
            faces = detect_faces(image, score=0.85, min_size=20)
            if not faces:
                noface.append(image_path.name)
            elif len(faces) > 1:
                multi.append(image_path.name)
            elif int(faces[0][2]) >= MIN_GOOD:
                single_ok.append(image_path.name)
            else:
                single_small.append(image_path.name)

        rows.append(
            {
                "person": person.name,
                "images": len(images),
                "single_good": len(single_ok),
                "single_small": len(single_small),
                "multi_face": len(multi),
                "no_face": len(noface),
                "small_files": " ".join(single_small),
                "multi_files": " ".join(multi),
                "noface_files": " ".join(noface),
            }
        )

    header = f"{'person':14} {'imgs':>5} {'ok>=80px':>9} {'small':>6} {'multi':>6} {'none':>5}"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row['person']:14} {row['images']:>5} {row['single_good']:>9} "
            f"{row['single_small']:>6} {row['multi_face']:>6} {row['no_face']:>5}"
        )

    report = DATASET / "_enrollment_audit.csv"
    with report.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nreport: {report}")


if __name__ == "__main__":
    main()
