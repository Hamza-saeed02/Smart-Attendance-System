"""Group face crops by identity using SFace embeddings.

Detects every face in dataset/test, embeds it with OpenCV's SFace model, then
greedily clusters faces that look like the same person.

Output:
    dataset/_clusters/person_01/*.jpg
    dataset/_clusters/person_02/*.jpg
    dataset/_clusters/_sheets/person_01.jpg   <- contact sheet per cluster

Rename the person_NN folders to real names when you are happy with them.

A cluster must never contain two faces from the same photo (a person appears
once per photo). That rule is used to pick the clustering threshold
automatically.

Usage:
    python scripts/cluster_faces.py
    python scripts/cluster_faces.py --threshold 0.5
"""

import argparse
import csv
import shutil
from pathlib import Path

import cv2
import numpy as np

from common import read_image

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = ROOT / "dataset" / "test"
OUT_DIR = ROOT / "dataset" / "_clusters"
DETECTOR_MODEL = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = ROOT / "models" / "face_recognition_sface_2021dec.onnx"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def detect(image, min_size, score):
    height, width = image.shape[:2]
    detector = cv2.FaceDetectorYN.create(
        str(DETECTOR_MODEL), "", (width, height), score, 0.3, 500
    )
    detector.setInputSize((width, height))
    _, raw = detector.detect(image)
    if raw is None:
        return []
    faces = [f for f in raw if int(f[2]) >= min_size]
    faces.sort(key=lambda f: (-f[2] * f[3], f[0]))
    return faces


def embed(recognizer, image, face):
    row = np.asarray(face, dtype=np.float32).reshape(1, -1)
    aligned = recognizer.alignCrop(image, row)
    feat = recognizer.feature(aligned).flatten().astype(np.float32)
    norm = np.linalg.norm(feat)
    return feat / norm if norm else feat


def cluster(vectors, photo_ids, threshold):
    """Greedy nearest-centroid clustering. Returns list of member indices."""
    centroids = []
    members = []
    for index, vector in enumerate(vectors):
        best, best_sim = -1, -1.0
        for c, centroid in enumerate(centroids):
            sim = float(np.dot(vector, centroid))
            if sim > best_sim:
                best, best_sim = c, sim
        if best >= 0 and best_sim >= threshold:
            group = members[best]
            # a person appears at most once per photo -> same photo means merge error
            if any(photo_ids[m] == photo_ids[index] for m in group):
                centroids.append(vector.copy())
                members.append([index])
            else:
                centroids[best] = np.mean(vectors[group + [index]], axis=0)
                centroids[best] /= np.linalg.norm(centroids[best])
                group.append(index)
        else:
            centroids.append(vector.copy())
            members.append([index])
    return members


def violations(members, photo_ids):
    count = 0
    for group in members:
        photos = [photo_ids[m] for m in group]
        count += len(photos) - len(set(photos))
    return count


def contact_sheet(images, label, cols=6, tile=160):
    rows = max(1, (len(images) + cols - 1) // cols)
    sheet = np.full((rows * tile + 34, cols * tile, 3), 30, dtype=np.uint8)
    for i, img in enumerate(images):
        thumb = cv2.resize(img, (tile, tile), interpolation=cv2.INTER_AREA)
        r, c = divmod(i, cols)
        sheet[34 + r * tile : 34 + (r + 1) * tile, c * tile : (c + 1) * tile] = thumb
    cv2.putText(sheet, label, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    return sheet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=float, default=None,
                        help="cosine similarity cut-off (default: auto-tune)")
    parser.add_argument("--min-size", type=int, default=30)
    parser.add_argument("--score", type=float, default=0.85)
    args = parser.parse_args()

    for model in (DETECTOR_MODEL, RECOGNIZER_MODEL):
        if not model.exists():
            raise SystemExit(f"missing model: {model}")

    recognizer = cv2.FaceRecognizerSF.create(str(RECOGNIZER_MODEL), "")

    photos = sorted(p for p in TEST_DIR.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    vectors, crops, photo_ids, sources = [], [], [], []

    for photo in photos:
        image = read_image(photo)
        if image is None:
            continue
        for face in detect(image, args.min_size, args.score):
            vectors.append(embed(recognizer, image, face))
            x, y, w, h = [int(v) for v in face[:4]]
            pad = int(0.35 * max(w, h))
            x0, y0 = max(0, x - pad), max(0, y - pad)
            x1, y1 = min(image.shape[1], x + w + pad), min(image.shape[0], y + h + pad)
            crop = image[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            crops.append(crop)
            photo_ids.append(photo.stem)
            sources.append((photo.stem, len(crops)))

    vectors = np.asarray(vectors[: len(crops)], dtype=np.float32)
    print(f"embedded {len(crops)} faces from {len(photos)} photos\n")

    if args.threshold is None:
        best = None
        print(f"{'thr':>5} {'clusters':>9} {'violations':>11}")
        for thr in np.arange(0.30, 0.76, 0.02):
            groups = cluster(vectors, photo_ids, float(thr))
            v = violations(groups, photo_ids)
            print(f"{thr:>5.2f} {len(groups):>9} {v:>11}")
            score = (v, -len(groups))
            if best is None or score < best[0]:
                best = (score, float(thr))
        threshold = best[1]
        print(f"\nauto threshold: {threshold:.2f}\n")
    else:
        threshold = args.threshold

    groups = cluster(vectors, photo_ids, threshold)
    groups.sort(key=len, reverse=True)

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    (OUT_DIR / "_sheets").mkdir(parents=True, exist_ok=True)

    manifest = []
    for number, group in enumerate(groups, start=1):
        name = f"person_{number:02d}"
        folder = OUT_DIR / name
        folder.mkdir(parents=True, exist_ok=True)
        centroid = np.mean(vectors[group], axis=0)
        centroid /= np.linalg.norm(centroid) or 1.0
        for member in group:
            src_photo, idx = sources[member]
            filename = f"{src_photo}__{idx:02d}.jpg"
            cv2.imwrite(str(folder / filename), crops[member])
            manifest.append(
                {
                    "cluster": name,
                    "file": filename,
                    "source_photo": src_photo,
                    "sim": f"{float(np.dot(vectors[member], centroid)):.3f}",
                }
            )
        cv2.imwrite(
            str(OUT_DIR / "_sheets" / f"{name}.jpg"),
            contact_sheet([crops[m] for m in group], f"{name}  ({len(group)} faces)"),
        )
        print(f"{name:10} {len(group):>3} faces  photos: {len(set(photo_ids[m] for m in group))}")

    with (OUT_DIR / "manifest.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["cluster", "file", "source_photo", "sim"])
        writer.writeheader()
        writer.writerows(manifest)

    print(f"\nClusters: {OUT_DIR}")
    print(f"Sheets:   {OUT_DIR / '_sheets'}")


if __name__ == "__main__":
    main()

