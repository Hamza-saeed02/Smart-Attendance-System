"""Liveness (anti-spoofing) with two independent strategies.

Strategy A - passive LBP texture:
    A printed photo or a phone screen changes the high-frequency texture of a
    face. We describe each face with a 256-bin Local Binary Pattern histogram
    and measure the chi-square distance from the average histogram of the real
    enrollment photos. The score is 0.5 at the calibrated distance, so the
    verdict is `live` when score >= 0.50.

Strategy B - active blink challenge:
    A still photo or a replayed video cannot blink. We take a short burst of
    frames, crop the eye band of the largest face in each frame, and compare
    consecutive frames. A live blink produces a large, short spike in the
    eye-band difference; a static/replayed source stays flat.

Neither strategy is a security guarantee. Thresholds are calibrated on the
photos available on this machine; see BLOCKED.md for the missing real
print/screen captures.

Usage:
    python scripts/liveness.py --image path/to/face.jpg
    python scripts/liveness.py --frames path/to/frame_dir
    python scripts/liveness.py --image x.jpg --json
"""

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from common import DATASET_ROOT, ROOT, detect_faces, read_image

RUNS = ROOT / "runs"
REFERENCE_PATH = RUNS / "lbp_reference.npz"
SKIP_DIRS = {"test", "_crops", "_clusters", "_duplicates", "_unused"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
LIVE_THRESHOLD = 0.50
# Tuned on the synthetic burst sequences in runs/liveness_blink.csv: replayed
# frames score ~0, simulated blinks 1.1-8.9. 1.8 keeps 7/8 live proxies while
# rejecting every replay (needs re-tuning on real captured bursts).
BLINK_THRESHOLD = 1.8


# --------------------------------------------------------------- LBP


def lbp_histogram(gray):
    """8-neighbour Local Binary Pattern histogram (256 bins, normalised)."""
    image = cv2.resize(gray, (112, 112))
    image = cv2.GaussianBlur(image, (3, 3), 0).astype(np.int16)
    centre = image[1:-1, 1:-1]
    codes = np.zeros_like(centre, dtype=np.uint8)
    offsets = [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]
    for bit, (dy, dx) in enumerate(offsets):
        neighbour = image[1 + dy : image.shape[0] - 1 + dy, 1 + dx : image.shape[1] - 1 + dx]
        codes |= ((neighbour >= centre).astype(np.uint8) << bit)
    hist = np.bincount(codes.ravel(), minlength=256).astype(np.float32)
    total = hist.sum()
    return hist / total if total else hist


def crop_face(image, face, margin=0.18):
    height, width = image.shape[:2]
    x, y, w, h = [float(value) for value in face[:4]]
    mx, my = w * margin, h * margin
    x0 = max(0, int(x - mx))
    y0 = max(0, int(y - my))
    x1 = min(width, int(x + w + mx))
    y1 = min(height, int(y + h + my))
    return image[y0:y1, x0:x1]


def face_histogram(image, face):
    crop = crop_face(image, face)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    return lbp_histogram(gray)


def chi_square(first, second):
    numerator = (first - second) ** 2
    denominator = first + second + 1e-8
    return float(0.5 * np.sum(numerator / denominator))


def _enrollment_histograms():
    histograms = []
    for folder in sorted(DATASET_ROOT.iterdir()):
        if not folder.is_dir() or folder.name in SKIP_DIRS:
            continue
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            image = read_image(path)
            faces = detect_faces(image, score=0.85, min_size=20)
            if not faces:
                continue
            face = max(faces, key=lambda item: item[2] * item[3])
            histograms.append(face_histogram(image, face))
    return histograms


def reference_model(force=False):
    """Average LBP histogram of the real enrollment faces (cached)."""
    if REFERENCE_PATH.exists() and not force:
        data = np.load(REFERENCE_PATH)
        return data["mean"], data["std"]

    histograms = _enrollment_histograms()
    if not histograms:
        raise SystemExit("no enrollment photos found - run scripts/enroll.py first")
    stack = np.stack(histograms)
    mean = stack.mean(axis=0)
    std = stack.std(axis=0) + 1e-6

    # Leave-one-out distances tell us how much a *real* face normally deviates.
    leave_one_out = [
        chi_square(histograms[index], np.delete(stack, index, axis=0).mean(axis=0))
        for index in range(len(histograms))
    ]
    threshold = float(np.percentile(leave_one_out, 95) * 1.35)
    threshold = max(threshold, 1e-4)
    # score = 1 / (1 + (d / d0)^2) == 0.5 when d == d0
    RUNS.mkdir(exist_ok=True)
    np.savez(REFERENCE_PATH, mean=mean, std=std, threshold=threshold)
    print(
        f"calibrated LBP reference: {len(histograms)} real faces, "
        f"d0={threshold:.4f} (95th pct x1.35)",
        file=sys.stderr,
    )
    return mean, std


# --------------------------------------------------------------- strategies


def check_lbp(image, face):
    mean, _ = reference_model()
    hist = face_histogram(image, face)
    distance = chi_square(hist, mean)
    data = np.load(REFERENCE_PATH)
    d0 = float(data["threshold"])
    score = 1.0 / (1.0 + (distance / d0) ** 2)
    verdict = "live" if score >= LIVE_THRESHOLD else "spoof"
    return {
        "strategy": "lbp",
        "verdict": verdict,
        "score": round(float(score), 4),
        "threshold": LIVE_THRESHOLD,
        "distance": round(distance, 5),
        "detail": (
            f"LBP chi-square distance {distance:.4f} vs real-face cutoff {d0:.4f}. "
            "Printed photos and screens shift the texture histogram."
        ),
    }


def check_blink(frames):
    """Score a burst of frames on eye-band motion. Needs at least 4 frames."""
    readings = []
    for frame in frames:
        faces = detect_faces(frame, score=0.80, min_size=40)
        if not faces:
            continue
        x, y, w, h = [float(value) for value in max(faces, key=lambda f: f[2] * f[3])[:4]]
        band = frame[int(y + 0.22 * h) : int(y + 0.60 * h), int(x + 0.10 * w) : int(x + 0.90 * w)]
        if band.size == 0:
            continue
        gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY) if band.ndim == 3 else band
        readings.append(cv2.resize(gray, (120, 44)).astype(np.float32) / 255.0)

    if len(readings) < 4:
        return {
            "strategy": "blink",
            "verdict": "unknown",
            "score": 0.0,
            "threshold": BLINK_THRESHOLD,
            "frames": len(readings),
            "detail": f"Need at least 4 frames with a detectable face, got {len(readings)}.",
        }

    diffs = [float(np.mean(np.abs(a - b))) for a, b in zip(readings, readings[1:])]
    baseline = float(np.median(diffs)) + 1e-5
    peak = float(max(diffs))
    ratio = peak / baseline
    verdict = "live" if ratio >= BLINK_THRESHOLD else "spoof"
    return {
        "strategy": "blink",
        "verdict": verdict,
        "score": round(ratio, 4),
        "threshold": BLINK_THRESHOLD,
        "frames": len(readings),
        "detail": (
            f"Eye-band motion peak {peak * 100:.2f}% vs median {baseline * 100:.2f}% "
            f"(ratio {ratio:.2f}, need {BLINK_THRESHOLD}). A still photo or paused "
            "replay gives a flat ratio."
        ),
    }


def check_image(path, strategy="lbp"):
    image = read_image(Path(path))
    faces = detect_faces(image, score=0.85, min_size=20)
    if not faces:
        return {
            "strategy": strategy,
            "verdict": "unknown",
            "score": 0.0,
            "threshold": LIVE_THRESHOLD,
            "detail": "no face detected in the frame",
        }
    face = max(faces, key=lambda item: item[2] * item[3])
    if strategy == "blink":
        return check_blink([image])
    return check_lbp(image, face)


def check_frames(paths, strategy="blink"):
    frames = [read_image(Path(path)) for path in paths]
    return check_blink(frames)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="single image for the passive check")
    parser.add_argument("--frames", help="folder of burst frames for the blink check")
    parser.add_argument("--strategy", choices=("lbp", "blink"), default="lbp")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--recalibrate", action="store_true")
    args = parser.parse_args()

    if args.recalibrate:
        REFERENCE_PATH.unlink(missing_ok=True)

    if args.frames:
        folder = Path(args.frames)
        paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
        result = check_frames(paths, "blink")
    elif args.image:
        result = check_image(args.image, args.strategy)
    else:
        parser.print_help()
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['verdict']}  strategy={result['strategy']}  score={result['score']}")
        print(result["detail"])
    return 0 if result["verdict"] == "live" else 1


if __name__ == "__main__":
    sys.exit(main())
