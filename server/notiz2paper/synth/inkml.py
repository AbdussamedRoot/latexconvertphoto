"""InkML-Dateien (MathWriting) lesen.

Die Dateien sind fremde Daten: sie werden ausschließlich mit ``xml.etree``
als Daten geparst, nichts daraus wird ausgeführt.

Koordinaten bleiben wie in der Datei: x nach rechts, y nach *unten*.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

import numpy as np

INKML_NS = "{http://www.w3.org/2003/InkML}"

PathLike = Union[str, Path]


@dataclass
class Ink:
    """Eine handschriftliche Eingabe: Liste von Strichen + Metadaten."""

    strokes: list[np.ndarray]                     # je (N, 2) float64: x, y (y nach unten)
    times: list[np.ndarray] = field(default_factory=list)  # je (N,) ms (falls vorhanden)
    annotations: dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        """Ground Truth: ``normalizedLabel`` (falls vorhanden), sonst ``label``."""
        return self.annotations.get("normalizedLabel") or self.annotations.get("label", "")

    @property
    def sample_id(self) -> str:
        return self.annotations.get("sampleId", "")

    def bbox(self) -> tuple[float, float, float, float]:
        return strokes_bbox(self.strokes)


def strokes_bbox(strokes: list[np.ndarray]) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) über alle Punkte (leere Liste -> Nullbox)."""
    pts = [s for s in strokes if len(s)]
    if not pts:
        return (0.0, 0.0, 0.0, 0.0)
    allp = np.concatenate(pts, axis=0)
    return (float(allp[:, 0].min()), float(allp[:, 1].min()),
            float(allp[:, 0].max()), float(allp[:, 1].max()))


def _parse_trace(text: Optional[str]) -> tuple[np.ndarray, np.ndarray]:
    """Ein ``<trace>``-Inhalt "x y t, x y t, ..." -> (Punkte (N,2), Zeiten (N,))."""
    pts: list[tuple[float, float]] = []
    ts: list[float] = []
    if text:
        for chunk in text.split(","):
            vals = chunk.split()
            if len(vals) < 2:
                continue
            try:
                x, y = float(vals[0]), float(vals[1])
                t = float(vals[2]) if len(vals) > 2 else float("nan")
            except ValueError:
                continue
            if not (np.isfinite(x) and np.isfinite(y)):
                continue
            pts.append((x, y))
            ts.append(t)
    if not pts:
        return np.zeros((0, 2)), np.zeros((0,))
    return np.asarray(pts, dtype=np.float64), np.asarray(ts, dtype=np.float64)


def parse_inkml_string(text: Union[str, bytes]) -> Ink:
    """InkML-Text parsen (nur Daten: Annotationen + Traces)."""
    root = ET.fromstring(text)
    return _from_root(root)


def load_inkml(path: PathLike) -> Ink:
    """InkML-Datei laden."""
    root = ET.parse(str(path)).getroot()
    return _from_root(root)


def _from_root(root: ET.Element) -> Ink:
    ann: dict[str, str] = {}
    strokes: list[np.ndarray] = []
    times: list[np.ndarray] = []
    for el in root.iter():
        tag = el.tag.replace(INKML_NS, "")
        if tag == "annotation":
            key = el.get("type")
            if key:
                ann[key] = (el.text or "").strip()
        elif tag == "trace":
            p, t = _parse_trace(el.text)
            strokes.append(p)
            times.append(t)
    return Ink(strokes=strokes, times=times, annotations=ann)
