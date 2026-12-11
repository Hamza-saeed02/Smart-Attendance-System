"""Reproduce every evaluation table in one command.

    python scripts/evaluate_all.py

Runs calibration, plots, robustness/latency/ablation and liveness, then prints
a compact summary. Every number lands in runs/ - nothing is typed by hand.
"""

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
SCRIPTS = Path(__file__).resolve().parent


def run(name, *args):
    started = time.perf_counter()
    print(f"\n=== {name} " + "=" * (48 - len(name)))
    result = subprocess.run([sys.executable, str(SCRIPTS / args[0]), *args[1:]], cwd=ROOT)
    elapsed = time.perf_counter() - started
    if result.returncode != 0:
        print(f"!! {name} failed with exit code {result.returncode}")
        return False
    print(f"--- {name}: {elapsed:.1f}s")
    return True


def read_csv(name):
    path = RUNS / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def summary():
    calibration = read_csv("calibration.csv")
    eer_row = None
    if calibration:
        eer_row = min(calibration, key=lambda row: abs(float(row["FAR"]) - float(row["FRR"])))

    robustness = read_csv("robustness.csv")
    latency = read_csv("latency.csv")
    ablation = read_csv("ablation.csv")
    liveness = read_csv("liveness_summary.csv")
    blink = read_csv("liveness_blink.csv")

    payload = {
        "recognition": {
            "eer": float(eer_row["FAR"]) if eer_row else None,
            "eer_threshold": float(eer_row["threshold"]) if eer_row else None,
        },
        "robustness": [
            {"condition": row["condition"], "accuracy": float(row["accuracy"]),
             "expected": int(row["expected_faces"]), "wrong": int(row["wrong_identity"]),
             "missed": int(row["missed"])}
            for row in robustness
        ],
        "latency_ms": {row["stage"]: float(row["mean_ms"]) for row in latency},
        "ablation": [
            {"threshold": float(row["threshold"]), "FAR": float(row["FAR"]),
             "FRR": float(row["FRR"]), "pairs": int(row["genuine_pairs"]) + int(row["impostor_pairs"])}
            for row in ablation
        ],
        "liveness": [
            {"strategy": row["strategy"], "note": row["note"], "threshold": float(row["threshold"]),
             "real": int(row["real_samples"]), "spoof": int(row["spoof_samples"]),
             "BPCER": float(row["BPCER"]), "APCER_overall": float(row["APCER_overall"]),
             "latency_ms": float(row["latency_ms_mean"])}
            for row in liveness
        ],
        "blink": {
            "sequences": len(blink),
            "live_pass": sum(1 for row in blink if row["expected"] == "live" and row["verdict"] == "live"),
            "live_total": sum(1 for row in blink if row["expected"] == "live"),
            "replay_rejected": sum(1 for row in blink if row["expected"] == "replay" and row["verdict"] == "spoof"),
            "replay_total": sum(1 for row in blink if row["expected"] == "replay"),
        },
    }
    (RUNS / "summary.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("\n================ SUMMARY ================")
    recognition = payload["recognition"]
    print(f"EER {recognition['eer']:.2%} at threshold {recognition['eer_threshold']:.2f}")
    print("\nrobustness:")
    for row in payload["robustness"]:
        print(f"  {row['condition']:10} accuracy {row['accuracy']:.3f} "
              f"({row['expected'] - row['missed']}/{row['expected']}, wrong {row['wrong']})")
    print("\nlatency per stage (ms): " + ", ".join(f"{k} {v:.1f}" for k, v in payload["latency_ms"].items()))
    print("\nthreshold ablation:")
    for row in payload["ablation"]:
        print(f"  {row['threshold']:.2f}  FAR {row['FAR']:.4f}  FRR {row['FRR']:.4f}  ({row['pairs']} pairs)")
    print("\nliveness:")
    for row in payload["liveness"]:
        print(f"  {row['strategy']:5} {row['note']:20} BPCER {row['BPCER']:.3f} "
              f"APCER {row['APCER_overall']:.3f} ({row['real']} real / {row['spoof']} spoof)")
    blink = payload["blink"]
    print(f"  blink sequences {blink['sequences']}: live pass {blink['live_pass']}/{blink['live_total']}, "
          f"replay rejected {blink['replay_rejected']}/{blink['replay_total']}")
    print(f"\nsummary -> {RUNS / 'summary.json'}")


def main():
    RUNS.mkdir(exist_ok=True)
    steps = [
        ("calibration", "calibrate.py"),
        ("plots", "plot_metrics.py"),
        ("robustness / latency / ablation", "evaluate_robustness.py"),
        ("liveness", "evaluate_liveness.py"),
    ]
    failures = [name for name, script in steps if not run(name, script)]
    summary()
    if failures:
        print("\nfailed steps: " + ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
