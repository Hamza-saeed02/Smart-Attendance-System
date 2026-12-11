"""Normalise dataset/test/labels.csv.

WPS/Excel often splits the identity column across extra columns and adds
typos. This rewrites the file as strictly two columns:

    file,present_identities

Identity names are lower-cased, de-duplicated, sorted, and any unknown person
is collapsed to a single `unknown` token.

Usage:
    python scripts/clean_labels.py
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "dataset" / "test" / "labels.csv"

# Known enrolled identities (folder names, lower-case).
KNOWN = {"ahmed", "abdurrahman", "haider", "hamza", "mazin", "unknown"}

# Common misspellings -> canonical name.
ALIASES = {
    "abdurrahmna": "abdurrahman",
    "abdurrhaman": "abdurrahman",
    "abdur rahman": "abdurrahman",
    "unknow": "unknown",
    "unkown": "unknown",
    "unknowns": "unknown",
}

ORDER = ["ahmed", "abdurrahman", "haider", "hamza", "mazin", "unknown"]


def normalise(raw_cells):
    tokens = []
    for cell in raw_cells:
        for part in cell.replace(";", ",").split(","):
            name = part.strip().strip('"').strip().lower()
            if not name:
                continue
            name = ALIASES.get(name, name)
            tokens.append(name)
    seen = {t for t in tokens if t in KNOWN}
    return sorted(seen, key=lambda n: ORDER.index(n))


def main() -> int:
    if not LABELS.exists():
        print(f"missing: {LABELS}")
        return 1

    rows = list(csv.reader(LABELS.read_text(encoding="utf-8-sig").splitlines()))
    if not rows:
        print("empty file")
        return 1

    header, body = rows[0], rows[1:]
    out = []
    for row in body:
        if not row or not row[0].strip():
            continue
        filename = row[0].strip().strip('"')
        identities = normalise(row[1:])
        out.append([filename, ",".join(identities)])

    with LABELS.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "present_identities"])
        writer.writerows(out)

    print(f"cleaned {len(out)} rows -> {LABELS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
