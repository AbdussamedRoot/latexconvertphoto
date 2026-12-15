"""Kalibrierung **ohne Drucker**: Zeichen zeilenweise auf eigenes (kariertes) Papier schreiben.

Die App zeigt Zeile für Zeile, was abzuschreiben ist (``ZEILEN``):

* jede Zeile auf eine eigene Karo-Zeile, dazwischen **eine Zeile frei**,
* zwischen zwei Zeichen **ein Kästchen frei**,
* jedes Zeichen einmal, nichts anderes aufs Blatt (keine Nummern, keine Überschrift).

Beim Auswerten ist bekannt, wie viele Zeilen und wie viele Zeichen je Zeile auf dem Foto stehen.
Deshalb werden einfach die größten Lücken als Trenner genommen: N Zeilen → die N−1 größten
waagrechten Lücken, n Zeichen → die n−1 größten senkrechten Lücken. Sind die gewählten Lücken
nicht deutlich größer als die übrigen, gibt es eine Warnung statt eines stillen Fehlers.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .calibration import (DIGITS, GREEK_LOWER, GREEK_UPPER, INDEX_EXAMPLES, LATIN, OPERATORS,
                          ExtractionResult, safe_name)


def _teilen(xs: list[str], n: int) -> list[list[str]]:
    return [xs[i:i + n] for i in range(0, len(xs), n)]


ZEILEN: list[list[str]] = (_teilen(LATIN[:26], 9) + _teilen(LATIN[26:], 9) + _teilen(GREEK_LOWER, 9)
                           + _teilen(GREEK_UPPER, 8) + [DIGITS] + _teilen(OPERATORS, 7)
                           + _teilen(INDEX_EXAMPLES, 5))

_UNICODE = {r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ", r"\epsilon": "ϵ",
            r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η", r"\theta": "θ", r"\vartheta": "ϑ",
            r"\iota": "ι", r"\kappa": "κ", r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν", r"\xi": "ξ",
            r"\pi": "π", r"\rho": "ρ", r"\sigma": "σ", r"\tau": "τ", r"\upsilon": "υ", r"\phi": "ϕ",
            r"\varphi": "φ", r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω", r"\Gamma": "Γ", r"\Delta": "Δ",
            r"\Theta": "Θ", r"\Lambda": "Λ", r"\Xi": "Ξ", r"\Pi": "Π", r"\Sigma": "Σ", r"\Upsilon": "Υ",
            r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω", r"\nabla": "∇", r"\partial": "∂",
            r"\wedge": "∧", r"\otimes": "⊗", r"\oplus": "⊕", r"\int": "∫", r"\oint": "∮", r"\sum": "∑",
            r"\infty": "∞", r"\pm": "±", r"\in": "∈", "'": "′ (Strich)", "*": "* (Stern)"}


def anzeige(sym: str) -> str:
    """Lesbare Form für die App (Bilder der Zeilen gibt es zusätzlich vom Server)."""
    if sym in _UNICODE:
        return _UNICODE[sym]
    s = sym
    for k in sorted(_UNICODE, key=len, reverse=True):
        if k.startswith("\\"):
            s = s.replace(k, _UNICODE[k])
    return s.replace("{}", "").replace("{", "").replace("}", "")


def zeilen_info() -> list[dict]:
    return [{"nr": i + 1, "symbole": z, "anzeige": [anzeige(s) for s in z]} for i, z in enumerate(ZEILEN)]


def zeile_bild(nr: int, renderer=None, hoehe: int = 64) -> Optional[np.ndarray]:
    """Gesetzte Zeile (Graustufen) – so sieht die Vorlage in der App aus."""
    if not 1 <= nr <= len(ZEILEN):
        return None
    if renderer is None:
        from ..recognize.render import LatexRenderer
        renderer = LatexRenderer()
    teile = []
    for sym in ZEILEN[nr - 1]:
        img = renderer.render_one("formel", sym).image
        if img is None:
            continue
        s = (hoehe * 0.6) / max(1, img.shape[0]) if sym not in INDEX_EXAMPLES else (hoehe * 0.8) / max(1, img.shape[0])
        img = cv2.resize(img, (max(1, int(img.shape[1] * s)), max(1, int(img.shape[0] * s))),
                         interpolation=cv2.INTER_AREA)
        kachel = np.full((hoehe, img.shape[1] + 36), 255, np.uint8)
        y = (hoehe - img.shape[0]) // 2
        kachel[y:y + img.shape[0], 18:18 + img.shape[1]] = img
        teile.append(kachel)
    return np.hstack(teile) if teile else None


# --------------------------------------------------------------------------- Auswertung

def _laeufe(belegt: np.ndarray) -> list[tuple[int, int]]:
    """Zusammenhängende belegte Bereiche [a, b) einer 1D-Maske."""
    d = np.diff(np.concatenate([[0], belegt.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


def _trennen(laeufe: list[tuple[int, int]], n: int) -> tuple[Optional[list[tuple[int, int]]], bool]:
    """Teilt Läufe an den n−1 größten Lücken in n Gruppen. (Gruppen | None, Lücken eindeutig?)"""
    if len(laeufe) < n or n <= 0:
        return None, False
    if n == 1:
        return [(laeufe[0][0], laeufe[-1][1])], True
    luecken = [(laeufe[i + 1][0] - laeufe[i][1], i) for i in range(len(laeufe) - 1)]
    gewaehlt = sorted(luecken, reverse=True)[:n - 1]
    rest = sorted(luecken, reverse=True)[n - 1:]
    eindeutig = not rest or gewaehlt[-1][0] >= 1.4 * rest[0][0] + 2
    schnitte = sorted(i for _, i in gewaehlt)
    gruppen, start = [], 0
    for i in schnitte:
        gruppen.append((laeufe[start][0], laeufe[i][1]))
        start = i + 1
    gruppen.append((laeufe[start][0], laeufe[-1][1]))
    return gruppen, eindeutig


def zeilen_auswerten(foto_bgr: np.ndarray, von: int, bis: int, profil: Path) -> ExtractionResult:
    """Wertet ein Foto mit den Zeilen ``von``..``bis`` (1-basiert, einschließlich) aus."""
    from ..vision.prepare import prepare_page

    if not (1 <= von <= bis <= len(ZEILEN)):
        raise ValueError(f"Zeilen {von}–{bis} gibt es nicht (1–{len(ZEILEN)}).")
    zeilen = ZEILEN[von - 1:bis]
    seite = prepare_page(foto_bgr, aufrecht=True)
    ink = (seite.ink > 0).astype(np.uint8)
    lc = int(getattr(seite.paper, "left_cut_px", 0) or 0)
    if 0 < lc < ink.shape[1]:
        ink[:, :lc] = 0
    # Krümel (Rasterreste, Staub) entfernen
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    mindest = max(6, int(ink.shape[1] * 0.0006) ** 2)
    keep = np.zeros(n, np.uint8)
    H, W = ink.shape
    # Krümel und lange Linien (Rasterreste, Blattkante) weg – kein Zeichen ist so breit oder hoch
    keep[1:] = ((st[1:, cv2.CC_STAT_AREA] >= mindest) & (st[1:, cv2.CC_STAT_WIDTH] < 0.4 * W)
                & (st[1:, cv2.CC_STAT_HEIGHT] < 0.25 * H)).astype(np.uint8)
    ink = keep[lab]
    warnungen: list[str] = list(seite.quality.warnings) if seite.quality else []

    zeilen_laeufe = _laeufe(ink.sum(axis=1) > 0)
    baender, eindeutig = _trennen(zeilen_laeufe, len(zeilen))
    if baender is None:
        return ExtractionResult(-1, 0, {}, [s for z in zeilen for s in z],
                                warnungen + [f"Ich finde nur {len(zeilen_laeufe)} statt {len(zeilen)} Zeilen. "
                                             "Bitte zwischen den Zeilen je eine Karo-Zeile frei lassen und "
                                             "das ganze Blatt fotografieren."])
    if not eindeutig:
        warnungen.append("Die Zeilenabstände sind nicht eindeutig – bitte die Zuordnung unten prüfen.")
    gdir = Path(profil) / "glyphs"
    gdir.mkdir(parents=True, exist_ok=True)
    mpfad = gdir / "manifest.json"
    manifest: dict[str, list[str]] = json.loads(mpfad.read_text("utf-8")) if mpfad.exists() else {}
    gefunden: dict[str, list[str]] = {}
    fehlend: list[str] = []
    for zi, ((y0, y1), symbole) in enumerate(zip(baender, zeilen)):
        band = ink[y0:y1]
        spalten = _laeufe(band.sum(axis=0) > 0)
        teile, eind = _trennen(spalten, len(symbole))
        if teile is None:
            warnungen.append(f"Zeile {von + zi}: {len(spalten)} statt {len(symbole)} Zeichen gefunden – "
                             "zwischen den Zeichen je ein Kästchen frei lassen.")
            fehlend += symbole
            continue
        if not eind:
            warnungen.append(f"Zeile {von + zi}: Abstände zwischen den Zeichen nicht eindeutig – bitte prüfen.")
        for k, ((x0, x1), sym) in enumerate(zip(teile, symbole)):
            maske = band[:, x0:x1]
            ys = np.flatnonzero(maske.sum(axis=1))
            if ys.size == 0:
                fehlend.append(sym)
                continue
            pad = 6
            Y0, Y1 = max(0, y0 + ys[0] - pad), min(ink.shape[0], y0 + ys[-1] + 1 + pad)
            X0, X1 = max(0, x0 - pad), min(ink.shape[1], x1 + pad)
            crop = seite.clean[Y0:Y1, X0:X1]
            rel = f"glyphs/{safe_name(sym)}_frei_{von + zi:02d}_{k:02d}.png"
            cv2.imwrite(str(Path(profil) / rel), crop)
            gefunden.setdefault(sym, []).append(rel)
            liste = manifest.setdefault(sym, [])
            if rel not in liste:
                liste.insert(0, rel)
    mpfad.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    return ExtractionResult(-1, 0, gefunden, fehlend, warnungen)


def glyphen_liste(profil: Path) -> list[dict]:
    """Alle gespeicherten Schriftproben: [{symbol, anzeige, bilder: [rel. Pfade]}]."""
    mpfad = Path(profil) / "glyphs" / "manifest.json"
    if not mpfad.exists():
        return []
    manifest = json.loads(mpfad.read_text("utf-8"))
    return [{"symbol": s, "anzeige": anzeige(s), "bilder": [b for b in bs if (Path(profil) / b).is_file()]}
            for s, bs in manifest.items() if bs]


def glyphe_entfernen(profil: Path, rel: str) -> bool:
    mpfad = Path(profil) / "glyphs" / "manifest.json"
    if not mpfad.exists():
        return False
    manifest = json.loads(mpfad.read_text("utf-8"))
    weg = False
    for s in list(manifest):
        if rel in manifest[s]:
            manifest[s].remove(rel)
            weg = True
            if not manifest[s]:
                del manifest[s]
    if weg:
        mpfad.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
        (Path(profil) / rel).unlink(missing_ok=True)
    return weg
