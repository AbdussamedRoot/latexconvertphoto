"""Interne Hilfsfunktionen und Konstanten der Bildvorbereitung."""
from __future__ import annotations

import math

import cv2
import numpy as np

SQRT2 = math.sqrt(2.0)
A4_MM = (210.0, 297.0)
A5_MM = (148.0, 210.0)

#: Mindestauflösung des entzerrten Blatts (px/mm, bezogen auf A4-Höhe), wird bei
#: gefundenem Blatt durch Hochskalieren erreicht (Deckel: ``max_side``).
TARGET_PX_PER_MM = 10.0


def odd(n: float, minimum: int = 1) -> int:
    """Nächste ungerade ganze Zahl >= minimum."""
    k = max(minimum, int(round(n)))
    return k if k % 2 == 1 else k + 1


def resize_long(img: np.ndarray, long_side: int, interp: int | None = None) -> tuple[np.ndarray, float]:
    """Skaliert so, dass die lange Kante ``long_side`` ist (nur verkleinern). Rückgabe (bild, faktor)."""
    h, w = img.shape[:2]
    f = long_side / float(max(h, w))
    if f >= 1.0:
        return img, 1.0
    out = cv2.resize(img, (max(1, int(round(w * f))), max(1, int(round(h * f)))),
                     interpolation=interp if interp is not None else cv2.INTER_AREA)
    return out, f


def resize_by(img: np.ndarray, f: float, interp: int | None = None) -> np.ndarray:
    h, w = img.shape[:2]
    if abs(f - 1.0) < 1e-9:
        return img
    if interp is None:
        interp = cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC
    return cv2.resize(img, (max(1, int(round(w * f))), max(1, int(round(h * f)))), interpolation=interp)


def to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def to_bgr(img: np.ndarray) -> np.ndarray:
    if img.ndim == 3:
        return img
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


def scale_matrix(sx: float, sy: float | None = None) -> np.ndarray:
    sy = sx if sy is None else sy
    return np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1]], np.float64)


def translate_matrix(tx: float, ty: float) -> np.ndarray:
    return np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1]], np.float64)


def rotation_matrix_deg(angle_deg: float, cx: float, cy: float) -> np.ndarray:
    """3x3-Drehung um (cx, cy); positiver Winkel = gegen den Uhrzeigersinn (wie OpenCV)."""
    m = cv2.getRotationMatrix2D((float(cx), float(cy)), float(angle_deg), 1.0)
    return np.vstack([m, [0, 0, 1]]).astype(np.float64)


def rot90_matrix(k: int, w: int, h: int) -> np.ndarray:
    """3x3-Matrix, die ``np.rot90(img, k)`` (gegen den Uhrzeigersinn) für ein w x h-Bild entspricht."""
    k %= 4
    if k == 0:
        return np.eye(3)
    if k == 1:   # (x, y) -> (y, w-1-x)
        return np.array([[0, 1, 0], [-1, 0, w - 1], [0, 0, 1]], np.float64)
    if k == 2:
        return np.array([[-1, 0, w - 1], [0, -1, h - 1], [0, 0, 1]], np.float64)
    return np.array([[0, -1, h - 1], [1, 0, 0], [0, 0, 1]], np.float64)


def apply_h(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, np.float64).reshape(-1, 2)
    out = cv2.perspectiveTransform(pts.reshape(-1, 1, 2), np.asarray(H, np.float64))
    return out.reshape(-1, 2)


def clip_bbox(b, w: int, h: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = (int(round(v)) for v in b)
    x0, y0 = max(0, min(w, x0)), max(0, min(h, y0))
    x1, y1 = max(0, min(w, x1)), max(0, min(h, y1))
    return x0, y0, x1, y1


def robust_median(values, default: float) -> float:
    v = np.asarray(values, np.float64)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else float(default)


def polygon_area(q: np.ndarray) -> float:
    q = np.asarray(q, np.float64).reshape(-1, 2)
    x, y = q[:, 0], q[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
