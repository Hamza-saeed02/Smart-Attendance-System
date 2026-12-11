"""Name identity clusters by matching them against labels.csv.

cluster_faces.py produces person_01..person_NN folders. This script works out
which cluster is which student by comparing *which photos* each cluster
appears in with *which photos* each student is labelled in.

Usage:
    python scripts/name_clusters.py            # print the mapping
    python scripts/name_clusters.py --apply    # also rename the folders
"""

import argparse
import csv
import itertools
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLUSTERS = ROOT / "dataset" / "_clusters"
LABELS = ROOT / "dataset" / "test" / "labels.csv"


def cluster_photo_sets():
    out = {}
    for folder in sorted(p for p in CLUSTERS.iterdir() if p.is_dir() and p.name.startswith("person_")):
        photos = {f.name.split("__")[0] for f in folder.iterdir() if f.is_file()}
        out[folder.name] = photos
    return out


def identity_photo_sets():
    out = {}
    with LABELS.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            stem = Path(row["file"]).stem
            for name in (row["present_identities"] or "").split(","):
                name = name.strip()
                if name:
                    out.setdefault(name, set()).add(stem)
    return out


def jaccard(a, b):
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="rename cluster folders")
    parser.add_argument("--min-faces", type=int, default=3, help="ignore tiny clusters")
    args = parser.parse_args()

    clusters = cluster_photo_sets()
    identities = identity_photo_sets()

    usable = {k: v for k, v in clusters.items() if len(v) >= args.min_faces}
    print(f"usable clusters: {len(usable)}   identities: {len(identities)}")

    names = sorted(identities)
    keys = sorted(usable, key=lambda k: -len(usable[k]))[: len(names)]

    best = None
    for perm in itertools.permutations(names):
        score = sum(jaccard(usable[k], identities[n]) for k, n in zip(keys, perm))
        if best is None or score > best[0]:
            best = (score, perm)

    total, perm = best
    print(f"\nbest match score: {total:.2f} / {len(names)}\n")
    print(f"{'cluster':12} {'faces':>5} {'-> identity':16} {'jaccard':>8}")
    for cluster, name in zip(keys, perm):
        print(
            f"{cluster:12} {len(usable[cluster]):>5} {name:16} "
            f"{jaccard(usable[cluster], identities[name]):>8.2f}"
        )

    if args.apply:
        for cluster, name in zip(keys, perm):
            target = CLUSTERS / name
            if target.exists():
                print(f"skip (exists): {target.name}")
                continue
            (CLUSTERS / cluster).rename(target)
            print(f"renamed {cluster} -> {name}")
    else:
        print("\nrun again with --apply to rename the folders")


if __name__ == "__main__":
    main()
