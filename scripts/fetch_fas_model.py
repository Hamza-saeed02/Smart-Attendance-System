"""Download the neural anti-spoof model used by liveness.check_fas.

    python scripts/fetch_fas_model.py

ResNet-18 fine-tuned on CelebA-Spoof (binary live/spoof, input NHWC RGB
128x128, crop scale 1.6, EER threshold P(spoof) >= 0.3313). Source:
https://huggingface.co/haroonx02/face-antispoofing-resnet18
License: CelebA-Spoof non-commercial research use only - see the repo README.
Saved to models/ (gitignored) as anti_spoof_resnet18_fp16.onnx + .json config.
Safe to re-run; skips files that already exist.
"""

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
BASE = "https://huggingface.co/haroonx02/face-antispoofing-resnet18/resolve/main/onnx"
FILES = {
    "spoof_resnet18_s1.6_fp16.onnx": "anti_spoof_resnet18_fp16.onnx",
    "spoof_resnet18_s1.6.json": "anti_spoof_resnet18.json",
}


def main():
    MODELS.mkdir(exist_ok=True)
    for remote, local in FILES.items():
        target = MODELS / local
        if target.exists() and target.stat().st_size > 0:
            print(f"exists: {target}")
            continue
        url = f"{BASE}/{remote}"
        print(f"downloading {url}")
        urllib.request.urlretrieve(url, target)
        print(f"saved {target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
