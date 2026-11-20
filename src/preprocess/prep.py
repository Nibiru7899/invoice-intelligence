"""Preprocessing: EXIF orient -> optional receipt crop/deskew -> cap long side. OpenCV only."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps

VARIANTS = ("raw", "resize960", "resize1280", "crop1280")


def load_bgr(path: str) -> Any:
    """Load with EXIF orientation applied; returns BGR uint8 ndarray."""
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def cap_side(img: Any, max_side: int) -> Any:
    h, w = img.shape[:2]
    scale = max_side / max(h, w)
    if scale >= 1.0:
        return img
    return cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def crop_deskew(img: Any) -> Any:
    """Crop to the largest bright blob (the paper) and rotate it upright.

    Falls back to the input when no convincing receipt contour is found (area < 20% of image).
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (7, 7), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img
    c = max(contours, key=cv2.contourArea)
    if cv2.contourArea(c) < 0.2 * img.shape[0] * img.shape[1]:
        return img
    (cx, cy), (w, h), angle = cv2.minAreaRect(c)
    if w < h:  # make the long side vertical (receipts are tall)
        angle += 90.0
        w, h = h, w
    # normalise to the smallest rotation that makes the paper upright
    angle = ((angle + 45.0) % 90.0) - 45.0
    if abs(angle) > 25.0:  # implausible skew: leave alone
        return img
    rot = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    rotated = cv2.warpAffine(
        img, rot, (img.shape[1], img.shape[0]), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255)
    )
    x0, y0 = max(int(cx - min(w, h) / 2), 0), max(int(cy - max(w, h) / 2), 0)
    x1, y1 = int(cx + min(w, h) / 2), int(cy + max(w, h) / 2)
    crop = rotated[y0:y1, x0:x1]
    return crop if crop.size else img


def apply_variant(img: Any, variant: str) -> Any:
    if variant == "raw":
        return img
    if variant == "resize960":
        return cap_side(img, 960)
    if variant == "resize1280":
        return cap_side(img, 1280)
    if variant == "crop1280":
        return cap_side(crop_deskew(img), 1280)
    raise ValueError(f"unknown variant {variant}")
