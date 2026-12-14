"""Foto-Simulation: Blatt auf Tisch, Perspektive, Licht, Schatten, Rauschen, JPEG.

Alle Stärken sind Parameter (``PhotoEffects``), damit ein „Gegner-Agent“ später
extreme Werte testen kann. Die Abbildung Blatt (flach) -> Foto ist eine
Homographie (optional plus radiale Linsenverzeichnung); ``map_points`` bildet
beliebige Punkte des flachen Blattes ins Foto ab (für Ground-Truth-Quads).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Optional

import cv2
import numpy as np


@dataclass
class PhotoEffects:
    photo_size: tuple[int, int] = (2400, 3200)   # (Breite, Höhe) des Fotos
    sheet_scale: float = 0.88        # Blatthöhe / Fotohöhe (bzw. -breite, wenn begrenzend)
    offset: tuple[float, float] = (0.0, 0.0)     # Verschiebung (Anteil der Fotogröße)
    perspective: float = 0.04        # Eckenverschiebung (Anteil der Blattgröße), 0 = keine
    rotation_deg: float = 2.0        # Drehung des Blattes im Bild
    shadow: float = 0.25             # weicher Schatten (Hand/Handy) 0..1
    light_gradient: float = 0.15     # Helligkeitsverlauf 0..1
    vignette: float = 0.2            # Randabdunklung 0..1
    color_cast: float = 0.04         # Farbstich (Weißabgleich) 0..0.3
    brightness: float = 1.0          # Belichtung (Faktor)
    blur_sigma: float = 0.7          # Unschärfe (px, Gauß)
    motion_blur: float = 0.0         # Verwacklung (Länge px)
    noise: float = 2.5               # Sensorrauschen (Std in Grauwerten)
    sharpen: float = 0.3             # Nachschärfen wie Handy-ISP 0..1
    jpeg_quality: int = 90
    lens_k1: float = 0.0             # radiale Verzeichnung (Tonne > 0)
    background: str = "zufall"       # 'holz_hell' | 'holz_dunkel' | 'grau' | 'weiss' | 'stoff' | 'zufall'
    sheet_shadow: float = 0.35       # Schlagschatten des Blattes auf dem Tisch

    def to_dict(self) -> dict:
        d = asdict(self)
        d["photo_size"] = list(self.photo_size)
        d["offset"] = list(self.offset)
        return d


@dataclass
class PhotoResult:
    image: np.ndarray                # BGR uint8 (nach JPEG-Kompression)
    homography: np.ndarray           # 3x3: flaches Blatt -> Foto (vor Verzeichnung)
    lens_k1: float
    center: tuple[float, float]
    norm: float
    sheet_corners: list[list[float]]
    background: str
    jpeg_bytes: bytes = b""

    def map_points(self, pts) -> np.ndarray:
        return map_points(self.homography, pts, self.lens_k1, self.center, self.norm)


# ---------------------------------------------------------------------------
# Geometrie
# ---------------------------------------------------------------------------

def _distort(xy: np.ndarray, k1: float, c: tuple[float, float], norm: float) -> np.ndarray:
    """Unverzeichnete -> verzeichnete Bildkoordinaten (Fixpunkt-Iteration)."""
    if not k1:
        return xy
    u = (xy - np.asarray(c)) / norm
    d = u.copy()
    for _ in range(8):
        r2 = np.sum(d * d, axis=-1, keepdims=True)
        d = u / (1.0 + k1 * r2)
    return d * norm + np.asarray(c)


def map_points(H: np.ndarray, pts, k1: float = 0.0, c=(0.0, 0.0), norm: float = 1.0) -> np.ndarray:
    """Punkte des flachen Blattes (N, 2) -> Fotokoordinaten (N, 2)."""
    p = np.asarray(pts, np.float64).reshape(-1, 2)
    hom = np.hstack([p, np.ones((len(p), 1))]) @ H.T
    xy = hom[:, :2] / hom[:, 2:3]
    return _distort(xy, k1, c, norm)


def sheet_homography(sheet_wh: tuple[int, int], eff: PhotoEffects, rng: np.random.Generator) -> np.ndarray:
    """Homographie flaches Blatt -> Foto (Größe, Lage, Drehung, Perspektive)."""
    W, H = sheet_wh
    PW, PH = eff.photo_size
    s = min(eff.sheet_scale * PH / H, 0.97 * PW / W)
    cx = PW / 2 + eff.offset[0] * PW
    cy = PH / 2 + eff.offset[1] * PH
    src = np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float64)
    pts = (src - [W / 2, H / 2]) * s
    a = math.radians(eff.rotation_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    pts = pts @ R.T
    if eff.perspective > 0:
        sw, sh = W * s, H * s
        mag = eff.perspective
        # Kippung (Trapez) + zufällige Eckverschiebung
        tilt_y = rng.uniform(-1, 1) * mag * sw * 0.5
        tilt_x = rng.uniform(-1, 1) * mag * sh * 0.35
        pts[0] += [tilt_y, tilt_x * 0.3]
        pts[1] += [-tilt_y, -tilt_x * 0.3]
        pts[2] += [tilt_y * -0.2, tilt_x]
        pts[3] += [-tilt_y * -0.2, -tilt_x]
        pts += rng.normal(0, 0.45, (4, 2)) * mag * np.array([sw, sh]) * 0.35
    dst = pts + [cx, cy]
    return cv2.getPerspectiveTransform(src.astype(np.float32), dst.astype(np.float32)).astype(np.float64)


# ---------------------------------------------------------------------------
# Hintergründe
# ---------------------------------------------------------------------------

def _smooth_noise(h: int, w: int, rng: np.random.Generator, cell: int) -> np.ndarray:
    small = rng.standard_normal((max(2, h // cell + 2), max(2, w // cell + 2))).astype(np.float32)
    big = cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
    return big / (big.std() + 1e-6)


def make_background(kind: str, size: tuple[int, int], rng: np.random.Generator) -> tuple[np.ndarray, str]:
    """Tisch-Hintergrund (float32 BGR)."""
    W, H = size
    if kind == "zufall":
        kind = str(rng.choice(["holz_hell", "holz_hell", "holz_dunkel", "grau", "stoff", "weiss"],
                              p=[0.25, 0.15, 0.2, 0.2, 0.12, 0.08]))
    if kind.startswith("holz"):
        if kind == "holz_hell":
            base = np.array([rng.uniform(95, 130), rng.uniform(145, 175), rng.uniform(185, 215)], np.float32)
        else:
            base = np.array([rng.uniform(35, 55), rng.uniform(55, 80), rng.uniform(85, 115)], np.float32)
        ang = rng.uniform(-0.25, 0.25) + (math.pi / 2 if rng.random() < 0.5 else 0.0)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        u = xx * math.cos(ang) + yy * math.sin(ang)
        warp = _smooth_noise(H, W, rng, 300) * 40 + _smooth_noise(H, W, rng, 60) * 6
        freq = rng.uniform(0.018, 0.035)
        grain = np.sin((u + warp) * freq) * 0.5 + 0.5
        grain = grain ** 2.5
        fine = _smooth_noise(H, W, rng, 3)
        streak = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), sigmaX=1.0, sigmaY=1.0)
        val = 1.0 - 0.18 * grain + 0.02 * fine + 0.015 * streak + 0.05 * _smooth_noise(H, W, rng, 500)
        img = base[None, None, :] * val[..., None]
    elif kind == "grau":
        g = rng.uniform(95, 140)
        base = np.array([g * rng.uniform(0.97, 1.05), g, g * rng.uniform(0.95, 1.03)], np.float32)
        val = 1.0 + 0.03 * _smooth_noise(H, W, rng, 400) + 0.015 * rng.standard_normal((H, W)).astype(np.float32)
        img = base[None, None, :] * val[..., None]
    elif kind == "weiss":
        g = rng.uniform(190, 215)
        base = np.array([g, g * 1.01, g * 1.02], np.float32)
        val = 1.0 + 0.02 * _smooth_noise(H, W, rng, 400) + 0.01 * rng.standard_normal((H, W)).astype(np.float32)
        img = base[None, None, :] * val[..., None]
    else:  # stoff
        base = np.array([rng.uniform(70, 110), rng.uniform(45, 70), rng.uniform(30, 50)], np.float32)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        weave = 0.04 * np.sin(xx * 1.3) * np.sin(yy * 1.3)
        val = 1.0 + weave + 0.05 * _smooth_noise(H, W, rng, 200) + 0.03 * rng.standard_normal((H, W)).astype(np.float32)
        img = base[None, None, :] * val[..., None]
    return img.astype(np.float32), kind


# ---------------------------------------------------------------------------
# Hauptfunktion
# ---------------------------------------------------------------------------

def simulate_photo(paper: np.ndarray, rng: np.random.Generator, eff: PhotoEffects,
                   sheet_alpha: Optional[np.ndarray] = None) -> PhotoResult:
    """Flaches Papierbild (float32 BGR) -> simuliertes Handyfoto.

    ``sheet_alpha``: optionale Deckung des Blattes (z. B. Löcher = 0, dort scheint der Tisch durch).
    """
    Hs, Ws = paper.shape[:2]
    PW, PH = eff.photo_size
    Hm = sheet_homography((Ws, Hs), eff, rng)
    bg, bg_kind = make_background(eff.background, (PW, PH), rng)

    # Blatt verzerren (leicht vorgeglättet gegen Aliasing beim Verkleinern)
    scale = math.sqrt(abs(np.linalg.det(Hm[:2, :2]))) if Hm[2, 2] else 1.0
    src = paper
    if scale < 0.95:
        src = cv2.GaussianBlur(paper, (0, 0), 0.45 / max(scale, 0.2))
    warped = cv2.warpPerspective(src, Hm, (PW, PH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    sa = sheet_alpha if sheet_alpha is not None else np.ones((Hs, Ws), np.float32)
    mask = cv2.warpPerspective(sa.astype(np.float32), Hm, (PW, PH), flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT)
    mask = np.clip(mask, 0, 1)

    # Schlagschatten des Blattes auf dem Tisch
    if eff.sheet_shadow > 0:
        sh = cv2.GaussianBlur(mask, (0, 0), max(2.0, 0.006 * PH))
        M = np.float32([[1, 0, rng.uniform(4, 14)], [0, 1, rng.uniform(6, 18)]])
        sh = cv2.warpAffine(sh, M, (PW, PH))
        bg *= (1.0 - eff.sheet_shadow * sh)[..., None]
    img = bg * (1 - mask[..., None]) + warped * mask[..., None]

    yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32)
    light = np.full((PH, PW), eff.brightness, np.float32)
    # Helligkeitsverlauf
    if eff.light_gradient > 0:
        a = rng.uniform(0, 2 * math.pi)
        u = ((xx - PW / 2) * math.cos(a) + (yy - PH / 2) * math.sin(a)) / (0.5 * math.hypot(PW, PH))
        light *= 1.0 + eff.light_gradient * 0.5 * u
    # weicher Schatten (Hand/Handy) von einer Seite
    if eff.shadow > 0:
        side = int(rng.integers(0, 4))
        cxs = [rng.uniform(0.2, 0.8) * PW, PW * rng.uniform(1.0, 1.25), rng.uniform(0.2, 0.8) * PW,
               -PW * rng.uniform(0.0, 0.25)][side]
        cys = [-PH * rng.uniform(0.0, 0.2), rng.uniform(0.2, 0.8) * PH, PH * rng.uniform(1.0, 1.2),
               rng.uniform(0.2, 0.8) * PH][side]
        ax_, ay_ = rng.uniform(0.25, 0.45) * PW, rng.uniform(0.2, 0.4) * PH
        sm = np.zeros((PH // 8, PW // 8), np.float32)
        cv2.ellipse(sm, (int(cxs / 8), int(cys / 8)), (int(ax_ / 8), int(ay_ / 8)), rng.uniform(0, 180),
                    0, 360, 1.0, -1)
        sm = cv2.GaussianBlur(sm, (0, 0), rng.uniform(18, 35))
        sm = cv2.resize(sm, (PW, PH), interpolation=cv2.INTER_LINEAR)
        light *= 1.0 - eff.shadow * 0.55 * np.clip(sm, 0, 1)
    # Vignette
    if eff.vignette > 0:
        r2 = ((xx - PW / 2) / (PW / 2)) ** 2 + ((yy - PH / 2) / (PH / 2)) ** 2
        light *= 1.0 - eff.vignette * 0.35 * np.clip(r2 / 2.0, 0, 1) ** 1.2
    img *= light[..., None]
    del xx, yy

    # Farbstich (Weißabgleich): warm/kalt + leicht grün/magenta
    if eff.color_cast > 0:
        t = rng.uniform(-1, 1) * eff.color_cast
        g = rng.uniform(-0.4, 0.4) * eff.color_cast
        img *= np.array([1 - t, 1 + g, 1 + t], np.float32)[None, None, :]

    # Linsenverzeichnung
    center = (PW / 2.0, PH / 2.0)
    norm = 0.5 * math.hypot(PW, PH)
    if eff.lens_k1:
        yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32)
        ux, uy = (xx - center[0]) / norm, (yy - center[1]) / norm
        r2 = ux * ux + uy * uy
        f = 1.0 + eff.lens_k1 * r2
        mapx = (ux * f * norm + center[0]).astype(np.float32)
        mapy = (uy * f * norm + center[1]).astype(np.float32)
        img = cv2.remap(img, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        del xx, yy, mapx, mapy

    # Unschärfe (Defokus) und Verwacklung
    if eff.blur_sigma > 0:
        img = cv2.GaussianBlur(img, (0, 0), eff.blur_sigma)
    if eff.motion_blur > 0:
        L = max(2, int(round(eff.motion_blur)))
        k = np.zeros((L, L), np.float32)
        ang = rng.uniform(0, math.pi)
        c = (L - 1) / 2
        for t in np.linspace(-c, c, 4 * L):
            k[int(round(c + t * math.sin(ang))), int(round(c + t * math.cos(ang)))] = 1
        img = cv2.filter2D(img, -1, k / k.sum())

    # Sensorrauschen (signalabhängig, Luminanz + etwas Chroma)
    if eff.noise > 0:
        lum = rng.standard_normal((PH, PW)).astype(np.float32)
        chroma = rng.standard_normal((PH, PW, 3)).astype(np.float32)
        sig = np.sqrt(np.clip(img.mean(axis=2, keepdims=True), 1, 255) / 128.0)
        img += eff.noise * sig * (0.8 * lum[..., None] + 0.45 * chroma)
        del lum, chroma
    # Nachschärfen (Unsharp Mask)
    if eff.sharpen > 0:
        bl = cv2.GaussianBlur(img, (0, 0), 1.6)
        img = img + eff.sharpen * 0.6 * (img - bl)
    out = np.clip(img + 0.5, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), int(eff.jpeg_quality)])
    jpeg = buf.tobytes() if ok else b""
    if ok:
        out = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    corners = map_points(Hm, [[0, 0], [Ws, 0], [Ws, Hs], [0, Hs]], eff.lens_k1, center, norm)
    return PhotoResult(image=out, homography=Hm, lens_k1=eff.lens_k1, center=center, norm=norm,
                       sheet_corners=corners.round(1).tolist(), background=bg_kind, jpeg_bytes=jpeg)
