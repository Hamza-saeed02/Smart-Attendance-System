"""Shared helpers for the attendance pipeline."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
DATASET_ROOT = ROOT / "dataset"
DETECTOR_MODEL = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = ROOT / "models" / "face_recognition_sface_2021dec.onnx"

MAX_SIDE = 1600


def read_image(path):
    """Read an image as BGR, honouring EXIF rotation.

    cv2.imread ignores EXIF, so phone photos shot in portrait arrive rotated by
    90 degrees and face detection fails on them.
    """
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img)
        rgb = np.array(img.convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _nms(faces, iou_threshold=0.35):
    kept = []
    for face in sorted(faces, key=lambda f: -float(f[14])):
        x, y, w, h = face[:4]
        duplicate = False
        for other in kept:
            ox, oy, ow, oh = other[:4]
            x0, y0 = max(x, ox), max(y, oy)
            x1, y1 = min(x + w, ox + ow), min(y + h, oy + oh)
            inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
            union = w * h + ow * oh - inter
            if union > 0 and inter / union > iou_threshold:
                duplicate = True
                break
        if not duplicate:
            kept.append(face)
    return kept


def detect_faces(image, score=0.85, min_size=20, max_sides=(1600, 800, 400)):
    """Detect faces with YuNet across several input sizes, merge duplicates.

    YuNet's confidence collapses at both extremes: a 24 MP phone photo scores
    ~0.60 for a face that scores ~0.94 when the same photo is downscaled to
    0.5 MP. Running a few sizes and merging catches both close-ups and small
    faces in group shots.
    """
    height, width = image.shape[:2]
    found = []

    for max_side in max_sides:
        scale = min(1.0, max_side / max(height, width))
        frame = image
        if scale < 1.0:
            frame = cv2.resize(
                image,
                (int(width * scale), int(height * scale)),
                interpolation=cv2.INTER_AREA,
            )
        fh, fw = frame.shape[:2]
        detector = cv2.FaceDetectorYN.create(
            str(DETECTOR_MODEL), "", (fw, fh), score, 0.3, 500
        )
        detector.setInputSize((fw, fh))
        _, raw = detector.detect(frame)
        if raw is None:
            continue
        scaled = raw.copy()
        scaled[:, :14] /= scale
        found.extend(scaled)

    faces = _nms(found)
    faces = [f for f in faces if int(f[2]) >= min_size]
    faces.sort(key=lambda f: (-f[2] * f[3], f[0]))
    return faces


def normalise(vector):
    vector = np.asarray(vector, dtype=np.float32).flatten()
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


def embed_face(recognizer, image, face):
    """128-d SFace embedding for one detected face row."""
    row = np.asarray(face, dtype=np.float32).reshape(1, -1)
    aligned = recognizer.alignCrop(image, row)
    return normalise(recognizer.feature(aligned))


def create_recognizer():
    return cv2.FaceRecognizerSF.create(str(RECOGNIZER_MODEL), "")
