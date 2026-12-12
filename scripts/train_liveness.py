"""Train the single-photo liveness model (real vs print/screen/replay).

    python scripts/train_liveness.py

Real faces: enrollment photos (largest face) + every face in dataset/test.
Spoof faces: every face in runs/spoof_images/{print,screen,replay}, plus any
real captures a user drops into liveness_data/ organised as:

    liveness_data/real/...        liveness_data/print/...
    liveness_data/screen/...      liveness_data/replay/...

Saves runs/liveness_model.npz (logistic regression on liveness.photo_features)
and prints per-class accuracy on the training faces. Spoof samples under
runs/spoof_images are synthetic degradations, so expect optimistic numbers on
them; real captures in liveness_data/ are the honest test.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import DATASET_ROOT, ROOT, detect_faces, read_image  # noqa: E402
import liveness as lv  # noqa: E402

SPOOF_KINDS = ("print", "screen", "replay", "spoof")
REAL_KINDS = ("real", "live")


def faces_of(path, largest_only=False):
    image = read_image(Path(path))
    if image is None:
        return []
    faces = detect_faces(image, score=0.85, min_size=20)
    if not faces:
        return []
    if largest_only:
        faces = [max(faces, key=lambda item: item[2] * item[3])]
    out = []
    for face in faces:
        features = lv.photo_features(image, face)
        if features is not None:
            out.append(features)
    return out


def collect():
    X, y, kinds = [], [], []

    def add(rows, label, kind):
        for row in rows:
            X.append(row)
            y.append(label)
            kinds.append(kind)

    for folder in sorted(DATASET_ROOT.iterdir()):
        if not folder.is_dir() or folder.name in lv.SKIP_DIRS:
            continue
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() in lv.IMAGE_SUFFIXES and not folder.name == "test":
                add(faces_of(path, largest_only=True), 0, "real")
    test_dir = DATASET_ROOT / "test"
    if test_dir.exists():
        for path in sorted(test_dir.glob("*.jpg")):
            add(faces_of(path), 0, "real")

    roots = [ROOT / "runs" / "spoof_images", ROOT / "liveness_data"]
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in lv.IMAGE_SUFFIXES:
                continue
            parts = {part.lower() for part in path.relative_to(root).parts}
            if parts & set(REAL_KINDS):
                add(faces_of(path), 0, "real")
            elif parts & set(SPOOF_KINDS):
                kind = next(iter(parts & set(SPOOF_KINDS)))
                add(faces_of(path), 1, kind)
    return np.array(X), np.array(y), kinds


def train(X, y):
    mean = X.mean(axis=0)
    std = X.std(axis=0) + 1e-9
    Z = (X - mean) / std
    Z = np.hstack([Z, np.ones((len(Z), 1))])
    weights = np.zeros(Z.shape[1])
    # balance classes so the smaller real set is not swamped
    counts = np.bincount(y, minlength=2)
    sample_w = np.array([len(y) / (2 * counts[label]) for label in y])
    lr = 0.15
    for _ in range(1200):
        logits = Z @ weights
        probs = 1.0 / (1.0 + np.exp(-np.clip(logits, -30, 30)))
        grad = Z.T @ ((probs - y) * sample_w) / sample_w.sum() + 1e-4 * weights
        weights -= lr * grad
    return weights[:-1], float(weights[-1]), mean, std


def main():
    lv.REFERENCE_PATH.parent.mkdir(exist_ok=True)
    lv.reference_model()
    X, y, kinds = collect()
    if len(np.unique(y)) < 2:
        print("need both real and spoof faces; found", len(y), "faces")
        return 1
    w, b, mean, std = train(X, y)
    probs = 1.0 / (1.0 + np.exp(-np.clip(((X - mean) / std) @ w + b, -30, 30)))
    pred = (probs >= 0.5).astype(int)
    print(f"faces: {len(y)}  real={int((y==0).sum())}  spoof={int((y==1).sum())}")
    for label, name in ((0, "real"), (1, "spoof")):
        mask = y == label
        print(f"  {name}: {int((pred[mask] == label).sum())}/{int(mask.sum())} correct")
    for kind in sorted(set(kinds)):
        mask = np.array([k == kind for k in kinds])
        want = 1 if kind != "real" else 0
        print(f"  kind={kind}: {int((pred[mask] == want).sum())}/{int(mask.sum())} correct")
    np.savez(lv.MODEL_PATH, weights=w, bias=b, mean=mean, std=std,
             feature_names=np.array(lv.FEATURE_NAMES))
    print(f"saved {lv.MODEL_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
