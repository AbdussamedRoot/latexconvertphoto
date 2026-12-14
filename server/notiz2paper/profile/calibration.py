"""Kalibrierungsblatt für das persönliche Schriftprofil.

1. ``make_sheets(out_dir)`` erzeugt zwei A4-Seiten (PDF) mit Kästchen: in jedem Kästchen steht
   oben klein ein Zeichen (lateinisch, griechisch, Ziffern, ∇ ∂ δ ∧ ⊗ ⊕ ∫ ∮ ∑, Index-Beispiele,
   Komma-/Semikolon-Ableitungen); man schreibt es darunter zweimal in der eigenen Handschrift ab.
   In den Ecken sitzen ArUco-Marker – damit lässt sich das Foto exakt entzerren.
2. ``extract_glyphs(photo, profile_dir)`` findet die Marker, entzerrt das Blatt und schneidet
   jede Handschrift-Probe aus (``profile_dir/glyphs/…`` + ``manifest.json``).
3. ``make_sample_image(profile_dir)`` setzt daraus eine „Schriftprobe“ der typischen
   Verwechslungspaare (ν/v, ξ/ζ, ω/w, α/a, ∂/δ/d, 1/l/I, ε/∈, κ/k …) zusammen, die den
   Erkennungs-Durchläufen als Vergleich mitgegeben wird.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

# ----------------------------------------------------------------------------- Zeichenliste

LATIN = [c for c in "abcdefghijklmnopqrstuvwxyz"] + [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
GREEK_LOWER = [r"\alpha", r"\beta", r"\gamma", r"\delta", r"\epsilon", r"\varepsilon", r"\zeta", r"\eta",
               r"\theta", r"\vartheta", r"\iota", r"\kappa", r"\lambda", r"\mu", r"\nu", r"\xi", r"\pi",
               r"\rho", r"\sigma", r"\tau", r"\upsilon", r"\phi", r"\varphi", r"\chi", r"\psi", r"\omega"]
GREEK_UPPER = [r"\Gamma", r"\Delta", r"\Theta", r"\Lambda", r"\Xi", r"\Pi", r"\Sigma", r"\Upsilon",
               r"\Phi", r"\Psi", r"\Omega"]
DIGITS = list("0123456789")
OPERATORS = [r"\nabla", r"\partial", r"\wedge", r"\otimes", r"\oplus", r"\int", r"\oint", r"\sum",
             r"\infty", r"\pm", r"\in", r"'", r"*"]
INDEX_EXAMPLES = [r"x^{a}", r"x_{a}", r"T^{a}{}_{b}", r"\xi_{a;b}", r"A_{b,a}", r"\nabla_{[a}\xi_{b]}",
                  r"R_{ab}", r"g^{ab}", r"e^{a}{}_{\mu}", r"f'(r)"]

SYMBOLS: list[str] = LATIN + GREEK_LOWER + GREEK_UPPER + DIGITS + OPERATORS + INDEX_EXAMPLES

# Verwechslungspaare für die Schriftprobe
CONFUSION_GROUPS: list[list[str]] = [
    [r"\nu", "v"], [r"\xi", r"\zeta"], [r"\omega", "w"], [r"\alpha", "a"],
    [r"\partial", r"\delta", "d"], ["1", "l", "I"], [r"\epsilon", r"\varepsilon", r"\in"],
    [r"\kappa", "k"], [r"\phi", r"\varphi"], [r"\rho", "p"], [r"\eta", "n"], [r"\chi", "x"],
    [r"\tau", "t"], [r"x^{a}", r"x_{a}"], [r"\xi_{a;b}", r"A_{b,a}"],
]

# ----------------------------------------------------------------------------- Geometrie (mm)

PAGE_W, PAGE_H = 210.0, 297.0
MARKER = 14.0                       # Kantenlänge Marker (inkl. weißem Rand im PNG: nein)
MARKER_POS = [(12.0, 12.0), (184.0, 12.0), (12.0, 271.0), (184.0, 271.0)]   # linke obere Ecken
GRID_X0, GRID_Y0, GRID_X1, GRID_Y1 = 18.0, 42.0, 192.0, 266.0
COLS, ROWS = 6, 12
HEADER = 6.5                        # Höhe des Kopfbereichs mit dem gedruckten Zeichen
PX_PER_MM = 10.0
ARUCO_DICT = cv2.aruco.DICT_4X4_50


def cells_per_sheet() -> int:
    return COLS * ROWS


def n_sheets() -> int:
    return -(-len(SYMBOLS) // cells_per_sheet())


def cell_rect(idx: int) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) in mm des Kästchens Nr. idx (0-basiert, je Blatt)."""
    cw = (GRID_X1 - GRID_X0) / COLS
    ch = (GRID_Y1 - GRID_Y0) / ROWS
    r, c = divmod(idx, COLS)
    x0 = GRID_X0 + c * cw
    y0 = GRID_Y0 + r * ch
    return x0, y0, x0 + cw, y0 + ch


def marker_ids(sheet: int) -> list[int]:
    return [sheet * 4 + i for i in range(4)]


def safe_name(sym: str) -> str:
    s = sym.replace("\\", "").replace("{", "(").replace("}", ")").replace("^", "hoch").replace("_", "tief")
    s = s.replace("'", "strich").replace("*", "stern").replace(";", "semi").replace(",", "komma")
    s = s.replace("[", "eckauf").replace("]", "eckzu")
    s = re.sub(r"[^A-Za-z0-9()_-]", "_", s)
    if len(sym) == 1 and sym.isalpha():
        s = ("gross_" if sym.isupper() else "klein_") + sym
    return s


# ----------------------------------------------------------------------------- Blatt erzeugen

def _marker_png(path: Path, mid: int) -> None:
    d = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    img = cv2.aruco.generateImageMarker(d, mid, 600)
    cv2.imwrite(str(path), img)


def sheet_tex(sheet: int, marker_files: list[str]) -> str:
    syms = SYMBOLS[sheet * cells_per_sheet():(sheet + 1) * cells_per_sheet()]
    L = [r"\documentclass{article}", r"\usepackage[a4paper,margin=0mm]{geometry}",
         r"\usepackage[T1]{fontenc}", r"\usepackage{lmodern,amsmath,amssymb,graphicx,tikz}",
         r"\pagestyle{empty}", r"\begin{document}", r"\noindent\begin{tikzpicture}[x=1mm,y=-1mm]",
         rf"\path[use as bounding box] (0,0) rectangle ({PAGE_W},{PAGE_H - 0.5});"]
    for (x, y), f in zip(MARKER_POS, marker_files):
        L.append(rf"\node[anchor=north west,inner sep=0] at ({x},{y}) "
                 rf"{{\includegraphics[width={MARKER}mm,height={MARKER}mm]{{{f}}}}};")
    L.append(rf"\node[anchor=north west,font=\large\bfseries] at (32,13) "
             rf"{{Notiz2Paper -- Kalibrierungsblatt {sheet + 1}/{n_sheets()}}};")
    L.append(r"\node[anchor=north west,text width=145mm,font=\small] at (32,21) {Schreibe jedes Zeichen "
             r"\textbf{zweimal} in das Kästchen darunter -- genau so, wie du in deinen Notizen schreibst "
             r"(gleicher Stift). Nicht über die Linien schreiben. Danach das ganze Blatt mit allen vier "
             r"Ecken-Markern fotografieren.};")
    for i, sym in enumerate(syms):
        x0, y0, x1, y1 = cell_rect(i)
        L.append(rf"\draw[gray!70,line width=0.25mm] ({x0},{y0}) rectangle ({x1},{y1});")
        L.append(rf"\draw[gray!40,line width=0.15mm] ({x0},{y0 + HEADER}) -- ({x1},{y0 + HEADER});")
        label = sym if sym in ("'", "*") else sym
        L.append(rf"\node[anchor=north west,inner sep=0.8mm,text=black!75] at ({x0},{y0}) "
                 rf"{{\small $\mathstrut {label}$}};")
    L += [r"\end{tikzpicture}", r"\end{document}"]
    return "\n".join(L) + "\n"


def make_sheets(out_dir: Path, *, pdflatex: Optional[str] = None) -> list[Path]:
    """Erzeugt die Kalibrierungsblätter als PDF; gibt die Pfade zurück."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = pdflatex or shutil.which("pdflatex")
    if not exe:
        raise RuntimeError("pdflatex nicht gefunden – bitte TeX Live oder MiKTeX installieren.")
    paths = []
    for s in range(n_sheets()):
        with tempfile.TemporaryDirectory(prefix="n2p-kal-") as td:
            files = []
            for k, mid in enumerate(marker_ids(s)):
                fn = f"m{k}.png"
                _marker_png(Path(td) / fn, mid)
                files.append(fn)
            (Path(td) / "blatt.tex").write_text(sheet_tex(s, files), "utf-8")
            proc = subprocess.run([exe, "-interaction=nonstopmode", "-halt-on-error", "blatt.tex"], cwd=td,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                raise RuntimeError("Kalibrierungsblatt konnte nicht erzeugt werden:\n" + proc.stdout[-1500:])
            dst = out_dir / f"kalibrierungsblatt_{s + 1}.pdf"
            shutil.copy(Path(td) / "blatt.pdf", dst)
            paths.append(dst)
    return paths


# ----------------------------------------------------------------------------- Auswertung

@dataclass
class ExtractionResult:
    sheet: int
    found_markers: int
    glyphs: dict[str, list[str]]      # Symbol -> Dateien (relativ zum Profilordner)
    empty_cells: list[str]
    warnings: list[str]


def _marker_corners_mm(k: int) -> np.ndarray:
    x, y = MARKER_POS[k]
    return np.array([[x, y], [x + MARKER, y], [x + MARKER, y + MARKER], [x, y + MARKER]], np.float32)


def rectify_sheet(photo_bgr: np.ndarray) -> tuple[Optional[np.ndarray], int, int]:
    """Entzerrt ein Foto des Blattes auf 10 px/mm. Rückgabe (Bild, Blattnummer, Anzahl Marker)."""
    gray = cv2.cvtColor(photo_bgr, cv2.COLOR_BGR2GRAY) if photo_bgr.ndim == 3 else photo_bgr
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(ARUCO_DICT),
                                  cv2.aruco.DetectorParameters())
    corners, ids, _ = det.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        return None, -1, 0
    ids = ids.flatten().tolist()
    sheets = [i // 4 for i in ids]
    sheet = max(set(sheets), key=sheets.count)
    src, dst = [], []
    for c, mid in zip(corners, ids):
        if mid // 4 != sheet:
            continue
        src.append(c.reshape(4, 2))
        dst.append(_marker_corners_mm(mid % 4) * PX_PER_MM)
    n = len(src)
    if n < 2:
        return None, sheet, n
    H, _ = cv2.findHomography(np.vstack(src), np.vstack(dst), cv2.RANSAC, 3.0)
    if H is None:
        return None, sheet, n
    size = (int(PAGE_W * PX_PER_MM), int(PAGE_H * PX_PER_MM))
    return cv2.warpPerspective(photo_bgr, H, size, flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255)), sheet, n


def extract_glyphs(photo_bgr: np.ndarray, profile_dir: Path) -> ExtractionResult:
    profile_dir = Path(profile_dir)
    gdir = profile_dir / "glyphs"
    gdir.mkdir(parents=True, exist_ok=True)
    warped, sheet, n = rectify_sheet(photo_bgr)
    warnings: list[str] = []
    if warped is None:
        return ExtractionResult(sheet, n, {}, [], ["Ecken-Marker nicht gefunden – bitte das ganze Blatt "
                                                   "mit allen vier Ecken fotografieren."])
    if n < 4:
        warnings.append(f"Nur {n} von 4 Ecken-Markern erkannt – Ergebnis kann ungenau sein.")
    gray = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    bg = cv2.medianBlur(gray, 51)
    norm = cv2.divide(gray, np.maximum(bg, 1), scale=255)
    syms = SYMBOLS[sheet * cells_per_sheet():(sheet + 1) * cells_per_sheet()]
    manifest_path = profile_dir / "glyphs" / "manifest.json"
    manifest: dict[str, list[str]] = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    found: dict[str, list[str]] = {}
    empty: list[str] = []
    for i, sym in enumerate(syms):
        x0, y0, x1, y1 = cell_rect(i)
        m = 1.2
        X0, Y0 = int((x0 + m) * PX_PER_MM), int((y0 + HEADER + m) * PX_PER_MM)
        X1, Y1 = int((x1 - m) * PX_PER_MM), int((y1 - m) * PX_PER_MM)
        cell = norm[Y0:Y1, X0:X1]
        ink = (cell < 150).astype(np.uint8)
        ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        if ink.sum() < 40:
            empty.append(sym)
            continue
        ys, xs = np.nonzero(ink)
        pad = 6
        cy0, cy1 = max(0, ys.min() - pad), min(cell.shape[0], ys.max() + pad)
        cx0, cx1 = max(0, xs.min() - pad), min(cell.shape[1], xs.max() + pad)
        crop = cell[cy0:cy1, cx0:cx1]
        rel = f"glyphs/{safe_name(sym)}_{sheet + 1}_{i:02d}.png"
        cv2.imwrite(str(profile_dir / rel), crop)
        found.setdefault(sym, []).append(rel)
        lst = manifest.setdefault(sym, [])
        if rel not in lst:
            lst.append(rel)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    if len(empty) > len(syms) // 2:
        warnings.append(f"{len(empty)} Kästchen sind leer – wurde das Blatt vollständig ausgefüllt?")
    return ExtractionResult(sheet, n, found, empty, warnings)


# ----------------------------------------------------------------------------- Schriftprobe

def make_sample_image(profile_dir: Path, renderer=None, groups: list[list[str]] = CONFUSION_GROUPS,
                      max_width: int = 1800) -> Optional[np.ndarray]:
    """Setzt die Schriftprobe der Verwechslungspaare zusammen (None, wenn kein Profil)."""
    profile_dir = Path(profile_dir)
    mpath = profile_dir / "glyphs" / "manifest.json"
    if not mpath.exists():
        return None
    manifest = json.loads(mpath.read_text("utf-8"))
    if renderer is None:
        from ..recognize.render import LatexRenderer
        renderer = LatexRenderer()
    tiles: list[np.ndarray] = []
    H = 70
    for group in groups:
        parts = []
        for sym in group:
            files = manifest.get(sym, [])
            if not files:
                continue
            g = cv2.imread(str(profile_dir / files[0]), cv2.IMREAD_GRAYSCALE)
            if g is None:
                continue
            s = (H - 10) / max(1, g.shape[0])
            g = cv2.resize(g, (max(1, int(g.shape[1] * s)), H - 10), interpolation=cv2.INTER_AREA)
            lab = renderer.render_one("formel", sym).image
            if lab is None:
                continue
            ls = 26 / max(1, lab.shape[0])
            lab = cv2.resize(lab, (max(1, int(lab.shape[1] * ls)), 26), interpolation=cv2.INTER_AREA)
            w = max(g.shape[1], lab.shape[1]) + 16
            col = np.full((H + 34, w), 255, np.uint8)
            col[4:4 + lab.shape[0], 8:8 + lab.shape[1]] = lab
            col[32:32 + g.shape[0], 8:8 + g.shape[1]] = g
            parts.append(col)
        if len(parts) >= 2:
            sep = np.full((H + 34, 3), 120, np.uint8)
            row = parts[0]
            for p in parts[1:]:
                row = np.hstack([row, sep, p])
            tiles.append(np.pad(row, ((0, 0), (10, 30)), constant_values=255))
    if not tiles:
        return None
    # Zeilen umbrechen
    rows, cur, cur_w = [], [], 0
    for t in tiles:
        if cur and cur_w + t.shape[1] > max_width:
            rows.append(cur)
            cur, cur_w = [], 0
        cur.append(t)
        cur_w += t.shape[1]
    if cur:
        rows.append(cur)
    lines = []
    for r in rows:
        line = np.hstack(r)
        line = np.pad(line, ((0, 6), (0, max_width - line.shape[1])), constant_values=255)
        lines.append(line)
    return cv2.cvtColor(np.vstack(lines), cv2.COLOR_GRAY2BGR)
