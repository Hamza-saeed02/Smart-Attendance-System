"""Liveness (anti-spoofing) with two independent strategies.

Strategy A - passive single-photo check (the main check):
    Upload ONE photo of a face (or a class photo). Each detected face gets
    hand-crafted texture features: LBP chi-square distance to real enrollment
    faces, sharpness (Laplacian variance, gradient), FFT high-frequency energy
    and moire peak (screens), colour saturation and residual noise. A small
    logistic model (`runs/liveness_model.npz`, trained by
    `scripts/train_liveness.py` on real faces vs print/screen/replay samples)
    combines them into a spoof probability. Verdicts: `live` (real person) or
    `spoof`, with a heuristic guess of print vs screen. If no trained model
    exists, it falls back to the calibrated LBP distance alone.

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
MODEL_PATH = RUNS / "liveness_model.npz"
FEATURE_NAMES = ("lbp_dist", "log_laplacian", "gradient", "fft_hf", "fft_mf",
                 "log_moire_peak", "noise", "saturation", "fft_peak_fraction")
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


def photo_features(image, face):
    """Texture features that separate a real face from print/screen photos."""
    crop = crop_face(image, face)
    if crop.size == 0:
        return None
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    resized = cv2.resize(gray, (112, 112)).astype(np.float32)
    mean, _ = reference_model()
    distance = chi_square(lbp_histogram(gray), mean)
    laplacian = float(cv2.Laplacian(resized, cv2.CV_32F).var())
    gx = cv2.Sobel(resized, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(resized, cv2.CV_32F, 0, 1, ksize=3)
    gradient = float(np.mean(np.sqrt(gx * gx + gy * gy)))
    spectrum = np.abs(np.fft.fftshift(np.fft.rfft2(resized - resized.mean()))) ** 2
    height, width = spectrum.shape
    yy, xx = np.ogrid[:height, :width]
    radius = np.sqrt((yy - height // 2) ** 2 + (xx - width // 2) ** 2)
    total = float(spectrum.sum()) + 1e-9
    hf = float(spectrum[radius > 35].sum() / total)
    mf = float(spectrum[(radius > 12) & (radius <= 35)].sum() / total)
    annulus = spectrum[(radius > 20) & (radius < 50)]
    annulus_median = float(np.median(annulus)) + 1e-9 if annulus.size else 1e-9
    peak = float(annulus.max() / annulus_median) if annulus.size else 0.0
    peak_fraction = float(np.mean(annulus > 20 * annulus_median)) if annulus.size else 0.0
    residual = resized - cv2.GaussianBlur(resized, (3, 3), 0)
    noise = float(np.median(np.abs(residual)))
    saturation = (
        float(np.mean(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)[:, :, 1]))
        if crop.ndim == 3 else 0.0
    )
    return np.array([
        distance, np.log1p(laplacian), gradient, hf, mf,
        np.log1p(peak), noise, saturation, peak_fraction,
    ], dtype=np.float64)


def _load_model():
    if not MODEL_PATH.exists():
        return None
    try:
        data = np.load(MODEL_PATH)
        return data["weights"], float(data["bias"]), data["mean"], data["std"]
    except Exception:
        return None


def check_photo(image, face):
    """Single-photo liveness: real face vs printed photo / phone screen."""
    features = photo_features(image, face)
    if features is None:
        return {"strategy": "photo", "verdict": "unknown", "score": 0.0,
                "threshold": LIVE_THRESHOLD, "detail": "face too small"}
    model = _load_model()
    if model is None:
        result = check_lbp(image, face)
        result["strategy"] = "photo"
        result["suspected_source"] = None
        result["features"] = {
            name: round(float(value), 4)
            for name, value in zip(FEATURE_NAMES, features)
        }
        return result

    weights, bias, mean, std = model
    z = float(np.dot(weights, (features - mean) / std) + bias)
    spoof_probability = 1.0 / (1.0 + np.exp(-max(-30.0, min(30.0, z))))
    live_score = 1.0 - float(spoof_probability)
    verdict = "live" if spoof_probability < 0.5 else "spoof"
    suspected = None
    if verdict == "spoof":
        # Screens keep sharpness but add a strong FFT moire peak; prints lose
        # sharpness/saturation. Heuristic label only - the verdict is the model.
        suspected = (
            "phone screen" if features[5] > 6.5 and features[1] > 6.0 else "printed photo"
        )
    detail = (
        f"Real-face probability {live_score:.2f}. "
        f"LBP distance {features[0]:.4f}, sharpness {np.exp(features[1]) - 1:.0f}, "
        f"FFT moire peak {np.exp(features[5]) - 1:.0f}, saturation {features[7]:.0f}."
    )
    if suspected:
        detail += f" Looks like a {suspected} held to the camera."
    return {
        "strategy": "photo",
        "verdict": verdict,
        "score": round(live_score, 4),
        "spoof_probability": round(float(spoof_probability), 4),
        "threshold": 0.5,
        "suspected_source": suspected,
        "detail": detail,
        "features": {
            name: round(float(value), 4)
            for name, value in zip(FEATURE_NAMES, features)
        },
    }


def check_photo_all(image):
    """Run the photo check on every face in an image."""
    faces = detect_faces(image, score=0.85, min_size=20)
    if not faces:
        return {"strategy": "photo", "verdict": "unknown", "score": 0.0,
                "threshold": 0.5, "faces": 0,
                "detail": "no face detected in the photo"}
    results = [check_photo(image, face) for face in faces]
    live = sum(1 for item in results if item["verdict"] == "live")
    spoof = len(results) - live
    score = float(np.mean([item["score"] for item in results]))
    suspected = None
    if spoof:
        labels = [item.get("suspected_source") for item in results if item.get("suspected_source")]
        suspected = max(set(labels), key=labels.count) if labels else "printed photo or screen"
    return {
        "strategy": "photo",
        "verdict": "live" if spoof == 0 else "spoof",
        "score": round(score, 4),
        "threshold": 0.5,
        "faces": len(results),
        "live_faces": live,
        "spoof_faces": spoof,
        "suspected_source": suspected,
        "detail": (
            f"{live} of {len(results)} face(s) look real, {spoof} look like a "
            "printed photo or screen."
        ),
        "face_results": results,
    }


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
    if strategy == "blink":
        return check_blink([image])
    return check_photo_all(image)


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
        return 0

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['verdict']}  strategy={result['strategy']}  score={result['score']}")
        print(result["detail"])
    return 0 if result["verdict"] == "live" else 1


if __name__ == "__main__":
    sys.exit(main())
