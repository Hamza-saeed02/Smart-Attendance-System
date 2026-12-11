"""Robustness, latency and threshold-ablation evidence.

    python scripts/evaluate_robustness.py

Writes
    runs/robustness.csv         clean / blur / dark / downscale, per condition
    runs/robustness_detail.csv  one row per labelled photo and condition
    runs/latency.csv            per-stage milliseconds on this machine
    runs/ablation.csv           FAR / FRR / TAR at 0.40, 0.48, 0.55
"""

import csv
import sqlite3
import time
from pathlib import Path

import cv2
import numpy as np

from common import ROOT, create_recognizer, detect_faces, embed_face, read_image
from attendance import ACCEPT

DB_PATH = ROOT / "attendance.db"
TEST_DIR = ROOT / "dataset" / "test"
LABELS = TEST_DIR / "labels.csv"
RUNS = ROOT / "runs"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def load_templates():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT s.name, t.vector FROM templates t JOIN students s ON s.id = t.student_id"
    ).fetchall()
    conn.close()
    names = [row[0] for row in rows]
    vectors = np.array([np.frombuffer(row[1], dtype=np.float32) for row in rows])
    students = sorted(set(names))
    return students, {s: vectors[[i for i, n in enumerate(names) if n == s]] for s in students}


def load_labels():
    labels = {}
    with LABELS.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            present = {
                name.strip()
                for name in (row["present_identities"] or "").split(",")
                if name.strip() and name.strip() != "unknown"
            }
            labels[Path(row["file"]).stem] = present
    return labels


def conditions(image):
    yield "clean", image
    yield "blur", cv2.GaussianBlur(image, (0, 0), 2.0)
    dark = np.clip(image.astype(np.float32) * 0.45 + 4, 0, 255).astype(np.uint8)
    yield "dark", dark
    height, width = image.shape[:2]
    small = cv2.resize(image, (max(64, width // 2), max(64, height // 2)), interpolation=cv2.INTER_AREA)
    yield "downscale", small


def evaluate_photo(image, present, per_student, recognizer):
    faces = detect_faces(image, score=0.85, min_size=20)
    vectors = [embed_face(recognizer, image, face) for face in faces]
    scores = [
        {name: float((templates @ vector).max()) for name, templates in per_student.items()}
        for vector in vectors
    ]

    claimed, correct, wrong = set(), 0, 0
    matched = []
    for student in sorted(present):
        best_face, best_score = None, -1.0
        for index in range(len(vectors)):
            if index in claimed:
                continue
            value = scores[index][student]
            if value > best_score:
                best_face, best_score = index, value
        if best_face is None:
            continue
        claimed.add(best_face)
        if best_score >= ACCEPT:
            correct += 1
            matched.append(best_score)
        else:
            matched.append(best_score)

    for index in range(len(vectors)):
        if index in claimed:
            continue
        best_name, best_score = max(scores[index].items(), key=lambda item: item[1])
        if best_score >= ACCEPT and best_name not in present:
            wrong += 1

    missed = len(present) - correct
    return {
        "expected": len(present),
        "detected": len(faces),
        "correct": correct,
        "wrong": wrong,
        "missed": missed,
        "mean_score": float(np.mean(matched)) if matched else 0.0,
    }


def main():
    students, per_student = load_templates()
    labels = load_labels()
    recognizer = create_recognizer()
    RUNS.mkdir(exist_ok=True)
    photos = sorted(p for p in TEST_DIR.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)

    rows = {}
    detail = []
    for path in photos:
        present = labels.get(path.stem, set())
        if not present:
            continue
        image = read_image(path)
        for name, variant in conditions(image):
            result = evaluate_photo(variant, present, per_student, recognizer)
            bucket = rows.setdefault(
                name, {"condition": name, "photos": 0, "expected": 0, "detected": 0,
                       "correct": 0, "wrong": 0, "missed": 0, "scores": []}
            )
            bucket["photos"] += 1
            bucket["expected"] += result["expected"]
            bucket["detected"] += result["detected"]
            bucket["correct"] += result["correct"]
            bucket["wrong"] += result["wrong"]
            bucket["missed"] += result["missed"]
            bucket["scores"].append(result["mean_score"])
            detail.append({"photo": path.stem, "condition": name, **{
                key: result[key] for key in ("expected", "detected", "correct", "wrong", "missed")
            }, "mean_score": round(result["mean_score"], 4)})

    with (RUNS / "robustness.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["condition", "photos", "expected_faces", "detected_faces",
                         "correct", "wrong_identity", "missed", "accuracy", "mean_genuine_score"])
        for name in ("clean", "blur", "dark", "downscale"):
            bucket = rows.get(name)
            if not bucket:
                continue
            accuracy = bucket["correct"] / bucket["expected"] if bucket["expected"] else 0.0
            writer.writerow([name, bucket["photos"], bucket["expected"], bucket["detected"],
                             bucket["correct"], bucket["wrong"], bucket["missed"],
                             round(accuracy, 4), round(float(np.mean(bucket["scores"])), 4)])
            print(f"{name:10} photos {bucket['photos']:3}  expected {bucket['expected']:3}  "
                  f"correct {bucket['correct']:3}  wrong {bucket['wrong']:2}  "
                  f"missed {bucket['missed']:3}  acc {accuracy:.3f}")

    with (RUNS / "robustness_detail.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["photo", "condition", "expected", "detected",
                                                     "correct", "wrong", "missed", "mean_score"])
        writer.writeheader()
        writer.writerows(detail)

    # ---------------------------------------------------------- latency
    clean_photos = [read_image(path) for path in photos[:10]]
    detect_ms, embed_ms, match_ms = [], [], []
    for image in clean_photos:
        started = time.perf_counter()
        faces = detect_faces(image, score=0.85, min_size=20)
        detect_ms.append((time.perf_counter() - started) * 1000)
        for face in faces:
            started = time.perf_counter()
            vector = embed_face(recognizer, image, face)
            embed_ms.append((time.perf_counter() - started) * 1000)
            started = time.perf_counter()
            for templates in per_student.values():
                templates @ vector
            match_ms.append((time.perf_counter() - started) * 1000)

    with (RUNS / "latency.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["stage", "samples", "mean_ms", "p95_ms", "note"])
        for name, values, note in (
            ("detect", detect_ms, "YuNet, 3 scales, per photo"),
            ("embed", embed_ms, "SFace, per face"),
            ("match", match_ms, "cosine vs all templates, per face"),
        ):
            values = np.array(values)
            writer.writerow([name, len(values), round(float(values.mean()), 2),
                             round(float(np.percentile(values, 95)), 2), note])
            print(f"{name:7} n={len(values):3}  mean {values.mean():6.1f} ms  p95 {np.percentile(values, 95):6.1f} ms")

    # ---------------------------------------------------------- threshold ablation
    pairs = []
    with (RUNS / "pairs.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            pairs.append((float(row["score"]), row["pair"]))
    genuine = np.array([score for score, pair in pairs if pair == "genuine"])
    impostor = np.array([score for score, pair in pairs if pair == "impostor"])

    with (RUNS / "ablation.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["threshold", "FAR", "FRR", "TAR", "genuine_pairs", "impostor_pairs", "note"])
        notes = {
            0.40: "loose - more strangers accepted, fewer students rejected",
            0.48: "operating point",
            0.55: "strict - fewer strangers accepted, more students sent to review",
        }
        for threshold in (0.40, 0.48, 0.55):
            far = float((impostor >= threshold).mean())
            frr = float((genuine < threshold).mean())
            writer.writerow([threshold, round(far, 4), round(frr, 4), round(1 - frr, 4),
                             len(genuine), len(impostor), notes[threshold]])
            print(f"threshold {threshold:.2f}  FAR {far:.4f}  FRR {frr:.4f}  TAR {1 - frr:.4f}")

    print(f"\nwrote robustness.csv, robustness_detail.csv, latency.csv, ablation.csv")


if __name__ == "__main__":
    main()
