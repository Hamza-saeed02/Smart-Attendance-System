"""Draw the biometric figures the report needs.

Produces three PNGs in runs/:
    roc.png            TAR vs FAR
    det.png            FRR vs FAR (log axes)
    scores.png         genuine vs impostor score distributions

Usage:
    python scripts/plot_metrics.py
"""

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"


def read_scores():
    genuine, impostor = [], []
    with (RUNS / "pairs.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            (genuine if row["pair"] == "genuine" else impostor).append(float(row["score"]))
    return np.array(genuine), np.array(impostor)


def read_curve():
    thresholds, far, frr, tar = [], [], [], []
    with (RUNS / "calibration.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            thresholds.append(float(row["threshold"]))
            far.append(float(row["FAR"]))
            frr.append(float(row["FRR"]))
            tar.append(float(row["TAR"]))
    return map(np.array, (thresholds, far, frr, tar))


def main():
    genuine, impostor = read_scores()
    thresholds, far, frr, tar = read_curve()

    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot(far, tar, marker="o", markersize=3, color="#1f77b4")
    ax.set_xlabel("False Accept Rate (FAR)")
    ax.set_ylabel("True Accept Rate (TAR = 1 - FRR)")
    ax.set_title("ROC curve")
    ax.grid(alpha=0.3)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    fig.tight_layout()
    fig.savefig(RUNS / "roc.png", dpi=150)

    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot(np.maximum(far, 1e-3), np.maximum(frr, 1e-3), marker="o", markersize=3, color="#d62728")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("FAR (log)")
    ax.set_ylabel("FRR (log)")
    ax.set_title("DET curve")
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(RUNS / "det.png", dpi=150)

    fig, ax = plt.subplots(figsize=(7, 4))
    bins = np.linspace(-0.2, 1.0, 60)
    ax.hist(impostor, bins=bins, alpha=0.65, label=f"impostor (n={len(impostor)})", color="#d62728")
    ax.hist(genuine, bins=bins, alpha=0.65, label=f"genuine (n={len(genuine)})", color="#2ca02c")
    ax.axvline(0.48, color="black", linestyle="--", label="threshold 0.48")
    ax.set_xlabel("cosine similarity")
    ax.set_ylabel("count")
    ax.set_title("Genuine vs impostor scores")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(RUNS / "scores.png", dpi=150)

    print("wrote roc.png, det.png, scores.png")


if __name__ == "__main__":
    main()
