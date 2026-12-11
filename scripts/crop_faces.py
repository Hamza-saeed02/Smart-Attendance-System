"""Crop every face out of a folder of photos.

Group photos contain several people, but enrollment needs one face per image.
This scans a folder (default dataset/test), detects faces with YuNet, and writes
each face as its own file:

    dataset/_crops/<photo name>/face_01.jpg
    dataset/_crops/<photo name>/face_02.jpg
    ...
    dataset/_crops/_sheets/<photo name>.jpg   <- preview with numbered faces

Usage:
    python scripts/crop_faces.py
    python scripts/crop_faces.py --dir "../classroom_detector_dataset/mydataset/images/test"
"""

import argparse
import csv
import shutil
from pathlib import Path

import cv2

from common import ROOT, detect_faces

DEFAULT_DIR = ROOT / "dataset" / "test"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def make_sheet(image, faces, label):
    sheet = image.copy()
    for index, face in enumerate(faces, start=1):
        x, y, w, h = [int(v) for v in face[:4]]
        cv2.rectangle(sheet, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.putText(
            sheet,
            str(index),
            (x + 2, max(y - 6, 18)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2,
        )
    cv2.putText(sheet, label, (16, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
    return sheet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help="folder of photos to scan")
    parser.add_argument("--out", default=None, help="output folder (default dataset/_crops)")
    parser.add_argument("--min-size", type=int, default=40, help="minimum face width in px")
    parser.add_argument("--pad", type=float, default=0.25, help="padding around each crop")
    parser.add_argument("--score", type=float, default=0.85, help="YuNet confidence threshold")
    args = parser.parse_args()

    from common import read_image

    src = Path(args.dir).resolve()
    out_dir = Path(args.out) if args.out else ROOT / "dataset" / "_crops"
    out_dir = out_dir.resolve()
    sheet_dir = out_dir / "_sheets"

    if out_dir.exists():
        shutil.rmtree(out_dir)
    sheet_dir.mkdir(parents=True, exist_ok=True)

    photos = sorted(p for p in src.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    if not photos:
        raise SystemExit(f"no images in {src}")

    report = []
    for photo in photos:
        image = read_image(photo)
        height, width = image.shape[:2]
        faces = detect_faces(image, args.score, args.min_size)

        photo_dir = out_dir / photo.stem
        photo_dir.mkdir(parents=True, exist_ok=True)

        for index, face in enumerate(faces, start=1):
            x, y, w, h = [int(v) for v in face[:4]]
            pad_x, pad_y = int(w * args.pad), int(h * args.pad)
            x0, y0 = max(0, x - pad_x), max(0, y - pad_y)
            x1, y1 = min(width, x + w + pad_x), min(height, y + h + pad_y)
            cv2.imwrite(str(photo_dir / f"face_{index:02d}.jpg"), image[y0:y1, x0:x1])

        cv2.imwrite(
            str(sheet_dir / f"{photo.stem}.jpg"),
            make_sheet(image, faces, f"{photo.name}  ({len(faces)})"),
        )
        report.append(
            {
                "photo": photo.name,
                "faces": len(faces),
                "face_widths": " ".join(str(int(f[2])) for f in faces),
            }
        )

    with (out_dir / "report.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["photo", "faces", "face_widths"])
        writer.writeheader()
        writer.writerows(report)

    for row in report:
        print(f"{row['photo']:38} {row['faces']:>4}  widths: {row['face_widths']}")
    print(f"\nCrops:   {out_dir}")
    print(f"Preview: {sheet_dir}")


if __name__ == "__main__":
    main()
