"""Synthetischen Testsatz erzeugen (deterministisch).

    python3 -m notiz2paper.synth.make_testset --out testdaten/synthetisch --seed 1

12 Seiten s01–s12, gleichmäßig über kariert / liniert / blanko / Collegeblock / A5-Heft
und Fotobedingungen verteilt. Pro Seite ``sXX.jpg`` (Foto), ``sXX.tex`` (Ground Truth als
natürliches LaTeX) und ``sXX.json`` (Detail-Ground-Truth); dazu ``README.md`` und
``MANIFEST.json``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Optional, Sequence

from .page import GENERATOR, LIZENZ, PageSpec, make_page, write_sample

MAX_BYTES = 1_200_000

# id, Papier, Format, Stift, Löcher, Randlinie, Heft, Rahmen, durchgestrichen, Skizze, Herleitung,
# Index-Enge, Text, Formeln, Beschreibung, Foto-Effekte
SEITEN: list[dict] = [
    dict(id="s01", paper="kariert", fmt="A4", ink="blau", box=1, struck=1, sketch=0, deriv=1, tight=0.0,
         n_text=2, n_formel=8, desc="kariert A4, Kugelschreiber blau, Herleitung + Rahmen + Streichung",
         fx=dict(rotation_deg=1.5, perspective=0.03, shadow=0.15, blur_sigma=0.6, noise=2.0, brightness=1.0,
                 background="holz_hell")),
    dict(id="s02", paper="kariert", fmt="A4", ink="schwarz", box=1, struck=0, sketch=1, deriv=0, tight=0.3,
         n_text=3, n_formel=6, desc="kariert A4, Kugelschreiber schwarz, Skizze, engere Indizes",
         fx=dict(rotation_deg=-3.0, perspective=0.045, shadow=0.3, blur_sigma=0.8, noise=2.5, brightness=0.95,
                 background="grau")),
    dict(id="s03", paper="kariert", fmt="A4", ink="bleistift", box=0, struck=1, sketch=0, deriv=0, tight=0.0,
         n_text=3, n_formel=7, desc="kariert A4, Bleistift (hell, körnig)",
         fx=dict(rotation_deg=4.5, perspective=0.035, shadow=0.2, blur_sigma=0.7, noise=2.5, brightness=1.03,
                 background="holz_dunkel")),
    dict(id="s04", paper="liniert", fmt="A4", ink="blau", margin=True, box=1, struck=1, sketch=0, deriv=0,
         tight=0.0, n_text=3, n_formel=6, desc="liniert A4 mit Randlinie, blau",
         fx=dict(rotation_deg=-1.0, perspective=0.05, shadow=0.35, blur_sigma=0.7, noise=2.0, brightness=0.98,
                 background="stoff")),
    dict(id="s05", paper="liniert", fmt="A4", ink="schwarz", margin=True, box=0, struck=0, sketch=1, deriv=1,
         tight=0.0, n_text=2, n_formel=7, desc="liniert A4 mit Randlinie, schwarz, Skizze + Herleitung",
         fx=dict(rotation_deg=2.5, perspective=0.025, shadow=0.1, blur_sigma=0.9, noise=3.0, brightness=0.92,
                 background="holz_hell")),
    dict(id="s06", paper="liniert", fmt="A4", ink="blau", margin=True, holes=True, box=1, struck=1, sketch=0,
         deriv=0, tight=0.35, n_text=2, n_formel=7,
         desc="Collegeblock liniert (Lochrand, Randlinie), blau, engere Indizes",
         fx=dict(rotation_deg=-5.5, perspective=0.04, shadow=0.25, blur_sigma=0.6, noise=2.0, brightness=1.02,
                 background="holz_dunkel")),
    dict(id="s07", paper="blanko", fmt="A4", ink="schwarz", box=1, struck=0, sketch=0, deriv=0, tight=0.0,
         n_text=3, n_formel=7, desc="blanko A4, schwarz",
         fx=dict(rotation_deg=0.8, perspective=0.055, shadow=0.4, blur_sigma=0.8, noise=2.5, brightness=0.97,
                 background="grau")),
    dict(id="s08", paper="blanko", fmt="A4", ink="blau", box=0, struck=1, sketch=1, deriv=0, tight=0.0,
         n_text=2, n_formel=6, desc="blanko A4, blau, Skizze",
         fx=dict(rotation_deg=3.5, perspective=0.03, shadow=0.2, blur_sigma=1.0, noise=3.5, brightness=0.9,
                 background="holz_hell")),
    dict(id="s09", paper="kariert", fmt="A4", ink="blau", holes=True, box=1, struck=0, sketch=0, deriv=0,
         tight=0.0, n_text=3, n_formel=7, desc="Collegeblock kariert mit Lochrand, blau",
         fx=dict(rotation_deg=-2.0, perspective=0.04, shadow=0.3, blur_sigma=0.7, noise=2.0, brightness=1.0,
                 background="stoff")),
    dict(id="s10", paper="kariert", fmt="A4", ink="schwarz", holes=True, box=0, struck=1, sketch=0, deriv=0,
         tight=0.25, n_text=2, n_formel=8, desc="Collegeblock kariert mit Lochrand, schwarz",
         fx=dict(rotation_deg=5.8, perspective=0.05, shadow=0.15, blur_sigma=0.8, noise=3.0, brightness=0.95,
                 background="weiss")),
    dict(id="s11", paper="kariert", fmt="A5", ink="blau", heft=True, box=1, struck=0, sketch=0, deriv=0,
         tight=0.0, n_text=2, n_formel=5, desc="A5-Heft kariert (Falz, Klammern), blau",
         fx=dict(rotation_deg=-4.0, perspective=0.04, shadow=0.35, blur_sigma=0.7, noise=2.5, brightness=0.97,
                 background="holz_hell")),
    dict(id="s12", paper="liniert", fmt="A5", ink="bleistift", heft=True, box=0, struck=0, sketch=0, deriv=0,
         tight=0.0, n_text=2, n_formel=5, desc="A5-Heft liniert, Bleistift",
         fx=dict(rotation_deg=1.2, perspective=0.03, shadow=0.2, blur_sigma=0.6, noise=2.0, brightness=1.04,
                 background="grau")),
]


def page_spec(cfg: dict, seed: int, attempt: int = 0) -> PageSpec:
    base = seed * 1000 + int(cfg["id"][1:]) * 17 + attempt * 101
    return PageSpec(
        paper=cfg["paper"], fmt=cfg["fmt"], ink=cfg["ink"], seed=base, sample_id=cfg["id"],
        n_text=cfg["n_text"], n_formel=cfg["n_formel"], n_eingerahmt=cfg["box"],
        n_durchgestrichen=cfg["struck"], n_skizze=cfg["sketch"], n_herleitung=cfg["deriv"],
        anteil_physik=0.6, holes=cfg.get("holes", False), margin_line=cfg.get("margin", False),
        heft=cfg.get("heft", False), index_tightness=cfg["tight"], jpeg_quality=90, **cfg["fx"])


def check(cfg: dict, gt: dict) -> list[str]:
    """Abweichungen von den Vorgaben (leere Liste = ok)."""
    c = Counter(b["typ"] for b in gt["bloecke"])
    probs = []
    if not 2 <= c["text"] <= 3:
        probs.append(f"{c['text']} Textzeilen")
    nf = c["formel"] + c["eingerahmt"]
    if not 5 <= nf <= 8:
        probs.append(f"{nf} Formelzeilen")
    phys = sum(1 for b in gt["bloecke"] if b["typ"] in ("formel", "eingerahmt") and b["herkunft"] == "physikbank")
    if nf and phys / nf < 0.5:
        probs.append("Physik-Anteil < 50 %")
    for typ, key in (("eingerahmt", "box"), ("durchgestrichen", "struck"), ("skizze", "sketch")):
        if c[typ] != cfg[key]:
            probs.append(f"{typ}: {c[typ]} statt {cfg[key]}")
    groups = {b.get("gruppe") for b in gt["bloecke"] if b.get("gruppe")}
    if len(groups) != cfg["deriv"]:
        probs.append(f"Herleitungen: {len(groups)} statt {cfg['deriv']}")
    return probs


README = """# Synthetischer Testsatz (Notiz2Paper)

Erzeugt mit `{cmd}` (Generator `{gen}`, deterministisch).
Ziel: Fotos handschriftlicher Physik-Notizen mit **exakt bekanntem LaTeX**, um die
Erkennung (Zeichenfehlerrate, Anteil komplett richtiger Formeln) zu messen.
Echte Fotos des Schülers kommen nach `testdaten/echt/` (gleiches Dateiformat).

## Wie erzeugt

- **Handschrift ist echt menschlich** (MathWriting, Google 2024):
  - Formeln der *Physik-Bank* (Wald/ART: Killing-Vektoren, Komar-Integrale, Smarr-Formel
    für Kerr, Kerr-Schild Single Copy, Differentialformen, Tetraden) werden mit
    `matplotlib.mathtext` gesetzt; jedes Zeichen wird durch eine handgeschriebene
    Einzelglyphe (6423 Glyphen aus `symbols.jsonl`, Quell-Inks aus `train/`) ersetzt –
    pro Seite ein konsistenter „Schreiber“ (Neigung, bevorzugte Instanz je Zeichen,
    Abstände), Indizes kleiner und versetzt.
  - Formeln der Herkunft `mathwriting` sind **komplett echte Ausdrücke** aus dem Split
    `test/` (Ground Truth = `normalizedLabel`). Aus `valid/` wird nichts verwendet.
  - Deutscher Text in Druckschrift-Handschrift aus denselben Einzelglyphen
    (Umlaute = Grundbuchstabe + zwei Punkte, ß aus handgeschriebenem β), Inline-Mathe über
    dieselbe Formel-Komposition.
- Papier simuliert (12 px/mm): kariert 5 mm, liniert 8–9 mm (rote Randlinie), blanko,
  Collegeblock (4-fach-Lochung Ø 6 mm + Perforation), A5-Heft (Falzschatten, Klammern).
- Stift simuliert: Kugelschreiber blau/schwarz (leichte Breiten-/Druckschwankung,
  seltene Aussetzer), Bleistift (grau, heller, körnig).
- Foto simuliert: Tisch-Hintergrund, Perspektive, Drehung ≤ 6°, Beleuchtungsverlauf,
  weicher Schatten, Vignette, Farbstich, Rauschen, leichte Unschärfe, JPEG (≤ 1,2 MB).

## Dateien je Seite

- `sXX.jpg` – das Foto (ca. 2400×3200).
- `sXX.tex` – Ground Truth als natürliches LaTeX in Lesereihenfolge: Textzeilen als Absätze
  (eine Zeile je handgeschriebener Zeile, Inline-Mathe in `$...$`), jede Formelzeile als
  `\\[ ... \\]`, eingerahmte als `\\[ \\boxed{{...}} \\]`, zweizeilige Herleitungen als
  `align*`, Skizzen als `% SKIZZE`, durchgestrichene Zeilen nur als Kommentar
  `% DURCHGESTRICHEN: ...`.
- `sXX.json` – Detail-Ground-Truth: `bloecke` mit `typ` (text | formel | eingerahmt |
  durchgestrichen | skizze), `latex`, `herkunft` (physikbank | mathwriting | text | skizze),
  `bbox_flach` (x0, y0, x1, y1 im flachen Blatt, px, exklusiv), `quad_foto` (4 Ecken im Foto),
  ggf. `gruppe`/`zeile`/`align` (Herleitung) und `quelle_id` (MathWriting-Sample);
  außerdem `blatt_ecken_foto`, `homographie_flach_zu_foto`, `effekte`, `x_hoehe_px`.

LaTeX-Konvention (wie MathWriting `normalizedLabel`): Indizes immer in Klammern
(`\\xi_{{a}}`), Striche als `^{{\\prime}}`, Funktionen als Buchstaben (`cos`), kein `\\mathrm`.

## Seiten

| Seite | Beschreibung | Text | Formeln | davon Physik-Bank | Besonderheiten |
|---|---|---|---|---|---|
{rows}

Insgesamt {n} Seiten, {mb:.1f} MB.

## Lizenz / Quellen

Die Handschrift ist abgeleitet aus **MathWriting** (Gervais, Fadeeva, Maksai, Google 2024,
arXiv:2404.10690), Lizenz **CC BY-NC-SA 4.0** (https://creativecommons.org/licenses/by-nc-sa/4.0/);
die LaTeX-Ausdrücke von MathWriting stammen teilweise aus Wikipedia (CC BY-SA 4.0).
Dieser Testsatz steht daher ebenfalls unter **CC BY-NC-SA 4.0** (nicht kommerziell,
Namensnennung, Weitergabe unter gleichen Bedingungen).

## Bekannte Grenzen

- Glyphen eines „Schreibers“ stammen von verschiedenen MathWriting-Autoren (nur Neigung,
  Größe und Abstände sind vereinheitlicht); einzelne Glyphen sind schwer lesbar – wie in
  echter Handschrift (z. B. κ/k, ν/v, ω/w, ε/∈ sind bewusst verwechslungsnah).
- Formeln mit Symbolen ohne handgeschriebene Vorlage (z. B. `\\ell`, `\\star`, `\\mathcal`)
  werden nicht verwendet; `.`/`\\cdot`/Akzentpunkte werden synthetisch gezeichnet.
- Bei Ausdrücken der Herkunft `mathwriting` ist die Grundlinie geschätzt.
"""


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Synthetischen Testsatz erzeugen")
    ap.add_argument("--out", default="testdaten/synthetisch")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--nur", default="", help="nur diese Seiten, z. B. s01,s05")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    only = {s.strip() for s in args.nur.split(",") if s.strip()}
    pages = []
    for cfg in SEITEN:
        if only and cfg["id"] not in only:
            continue
        t0 = time.time()
        for attempt in range(12):
            spec = page_spec(cfg, args.seed, attempt)
            photo, gt = make_page(spec)
            probs = check(cfg, gt)
            if not probs:
                break
        info = write_sample(out, cfg["id"], photo, gt, max_bytes=MAX_BYTES)
        c = Counter(b["typ"] for b in gt["bloecke"])
        nf = c["formel"] + c["eingerahmt"]
        phys = sum(1 for b in gt["bloecke"] if b["typ"] in ("formel", "eingerahmt")
                   and b["herkunft"] == "physikbank")
        files = {}
        for ext in ("jpg", "tex", "json"):
            p = out / f"{cfg['id']}.{ext}"
            files[ext] = {"datei": p.name, "bytes": p.stat().st_size,
                          "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        extras = []
        for typ, name in (("eingerahmt", "Rahmen"), ("durchgestrichen", "durchgestrichen"), ("skizze", "Skizze")):
            if c[typ]:
                extras.append(name)
        if any(b.get("gruppe") for b in gt["bloecke"]):
            extras.append("„=“-Herleitung")
        pages.append({"id": cfg["id"], "beschreibung": cfg["desc"], "papier": gt["papier"],
                      "format": gt["format"], "stift": gt["stift"], "collegeblock": gt["collegeblock"],
                      "heft": gt["heft"], "seed": spec.seed, "versuch": attempt,
                      "abweichungen": probs, "textzeilen": c["text"], "formelzeilen": nf,
                      "physikbank": phys, "bloecke": dict(c), "besonderheiten": extras,
                      "jpeg_quality": info["jpeg_quality"], "dateien": files})
        print(f"{cfg['id']}: {nf} Formeln, {c['text']} Text, {info['jpg_bytes'] / 1e6:.2f} MB, "
              f"q={info['jpeg_quality']}, Versuch {attempt}, {time.time() - t0:.1f}s"
              + (f"  WARNUNG: {probs}" if probs else ""), file=sys.stderr)
    if only:
        return 0
    total = sum(f["bytes"] for p in pages for f in p["dateien"].values())
    manifest = {"generator": GENERATOR, "seed": args.seed,
                "befehl": f"python3 -m notiz2paper.synth.make_testset --out {args.out} --seed {args.seed}",
                "quelle": "synthetisch", "lizenz": LIZENZ + " – Testsatz ebenfalls CC BY-NC-SA 4.0",
                "anzahl_seiten": len(pages), "bytes_gesamt": total, "seiten": pages}
    (out / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = "\n".join(f"| {p['id']} | {p['beschreibung']} | {p['textzeilen']} | {p['formelzeilen']} | "
                     f"{p['physikbank']} | {', '.join(p['besonderheiten']) or '–'} |" for p in pages)
    (out / "README.md").write_text(README.format(cmd=manifest["befehl"], gen=GENERATOR, rows=rows,
                                                 n=len(pages), mb=total / 1e6), encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
