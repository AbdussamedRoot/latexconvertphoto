"""Genauigkeitsmessung der Erkennungs-Pipeline auf einem Testsatz.

Testsatz-Format (gilt für ``testdaten/echt`` und ``testdaten/synthetisch``): je Seite ein
Foto ``name.jpg`` (oder .jpeg/.png) und daneben ``name.tex`` mit dem korrekten LaTeX der Seite
(Textzeilen als normale Zeilen mit $…$, jede Formel als ``\\[ … \\]``, eingerahmte mit
``\\boxed{…}``, mehrzeilige Herleitungen als ``align*``, Durchgestrichenes weglassen).

Varianten:
  V1  ganze Seite, ein Durchlauf (Basislinie)
  V2  Layout + Zeilen-Ausschnitte, ein Durchlauf
  V3  Layout + drei unabhängige Durchläufe + Konsens
  V4  V3 + Prüf-Agent (Rendern + optischer Vergleich)
  V5  V4 + Mathe-Plausibilität (beeinflusst nur die Ampel)

Aufruf (Beispiel):
  python -m notiz2paper.eval.run_eval --daten ../testdaten/synthetisch --backend claude
  python -m notiz2paper.eval.run_eval --daten ../testdaten/synthetisch --backend queue --queue /tmp/q
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Optional

from ..latex import normalize, parse_page_tex
from ..recognize.backend import Backend, CachedBackend, ClaudeCodeBackend, QueueBackend
from ..recognize.pipeline import PageInput, Pipeline, PipelineConfig, items_to_blocks
from .metrics import aggregate, format_report, score_page

IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")

VARIANTS: dict[str, dict] = {
    "V1": dict(fullpage=True, layout_pass=False, passes=("A",), verify=False, plausibility=False),
    "V2": dict(passes=("A",), verify=False, plausibility=False),
    "V3": dict(passes=("A", "B", "C"), verify=False, plausibility=False),
    "V4": dict(passes=("A", "B", "C"), verify=True, plausibility=False),
    "V5": dict(passes=("A", "B", "C"), verify=True, plausibility=True),
    # Zweitmeinung durch ein lokales, offenes Modell (Pix2Text-MFR)
    "V3+M": dict(passes=("A", "B", "C"), verify=False, plausibility=False,
                 local_model="pix2text-mfr-1.5", local_mode="tiebreak"),
    "V3+Mv": dict(passes=("A", "B", "C"), verify=False, plausibility=False,
                  local_model="pix2text-mfr-1.5", local_mode="vote"),
}

VARIANT_NAMES = {
    "V1": "Ganze Seite, 1 Durchlauf",
    "V2": "Zeilen, 1 Durchlauf",
    "V3": "Zeilen, 3 Durchläufe + Konsens",
    "V4": "V3 + Prüf-Agent",
    "V5": "V4 + Plausibilität",
    "V3+M": "V3 + offenes Modell als Stichentscheid",
    "V3+Mv": "V3 + offenes Modell als volle Stimme",
}


def load_dataset(folder: Path, only: Optional[set[str]] = None) -> list[tuple[str, Path, Path]]:
    out = []
    for img in sorted(folder.iterdir()):
        if img.suffix.lower() not in IMG_EXT:
            continue
        tex = img.with_suffix(".tex")
        if not tex.exists():
            continue
        if only and img.stem not in only:
            continue
        out.append((img.stem, img, tex))
    return out


_PREPARED: dict = {}   # vorbereitete Seiten zwischen den Varianten wiederverwenden


def run_variant(name: str, samples, backend: Backend, base: PipelineConfig, log) -> tuple[list, int]:
    cfg = replace(base, **VARIANTS[name])
    pipe = Pipeline(cfg, backend, log=log, prepared_cache=_PREPARED)
    pages = [PageInput(page_no=i + 1, path=img, label=f"Seite {sid}") for i, (sid, img, _tex) in enumerate(samples)]
    results = pipe.run(pages)
    pending = sum(1 for r in results if r.pending_stage)
    return results, pending


def score_variant(results, samples) -> tuple[dict, list[dict]]:
    scores = []
    details = []
    for res, (sid, _img, tex) in zip(results, samples):
        gt = parse_page_tex(tex.read_text("utf-8"))
        pred = items_to_blocks(res.items)
        sc = score_page(pred, gt)
        scores.append(sc)
        details.append({"seite": sid, "score": _jsonable(sc), "items": [it.to_dict() for it in res.items],
                        "qualitaet": asdict(res.quality) if res.quality else None})
    return aggregate(scores), details


def _jsonable(obj):
    try:
        return asdict(obj)
    except TypeError:
        return obj


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Genauigkeit der Erkennung messen")
    ap.add_argument("--daten", required=True, type=Path, help="Ordner mit Fotos + .tex")
    ap.add_argument("--seiten", default="", help="nur diese Seiten (Komma-getrennt, ohne Endung)")
    ap.add_argument("--varianten", default="V1,V2,V3,V4,V5")
    ap.add_argument("--backend", choices=["claude", "queue"], default="claude")
    ap.add_argument("--queue", type=Path, default=None, help="Ordner für Aufträge (backend=queue)")
    ap.add_argument("--cache", type=Path, default=None, help="Antwort-Cache (empfohlen)")
    ap.add_argument("--modell", default="opus")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--glossar", default="", help="Komma-getrennte LaTeX-Symbole für den Prompt oder 'standard' (Projekt-Glossar)")
    ap.add_argument("--aus", type=Path, default=None, help="Ordner für Bericht + Details")
    ap.add_argument("--modellordner", type=Path, default=None,
                    help="Ordner des lokalen Zweitmeinungs-Modells (Varianten V3+M, V3+Mv)")
    ap.add_argument("--streng", action="store_true",
                    help="Aufrecht/kursiv (\\mathrm{tr} gegen tr) als Fehler zählen")
    args = ap.parse_args(argv)
    if args.streng:
        from . import metrics as _m
        _m.UPRIGHT_TOLERANT = False

    only = {s.strip() for s in args.seiten.split(",") if s.strip()} or None
    samples = load_dataset(args.daten, only)
    if not samples:
        print(f"Keine Testseiten (Foto + .tex) in {args.daten} gefunden.", file=sys.stderr)
        return 2
    log = lambda m: print(m, file=sys.stderr)  # noqa: E731
    if args.backend == "queue":
        if not args.queue:
            print("--queue fehlt", file=sys.stderr)
            return 2
        backend: Backend = QueueBackend(args.queue)
    else:
        backend = ClaudeCodeBackend(max_parallel=args.parallel, log=log)
    if args.cache:
        backend = CachedBackend(backend, args.cache)
    if args.glossar.strip().lower() == "standard":
        from ..profile.glossary import Glossary
        glossary = Glossary.default().for_prompt()
    else:
        glossary = [g.strip() for g in args.glossar.split(",") if g.strip()]
    base = PipelineConfig(model=args.modell, glossary=glossary, local_model_dir=args.modellordner)

    t0 = time.time()
    out_dir = args.aus or (args.daten / "_auswertung")
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, dict] = {}
    any_pending = 0
    for v in [x.strip() for x in args.varianten.split(",") if x.strip()]:
        results, pending = run_variant(v, samples, backend, base, log)
        if pending:
            any_pending += pending
            log(f"{v}: {pending} Seite(n) warten noch auf Antworten.")
            continue
        agg, details = score_variant(results, samples)
        summary[v] = agg
        (out_dir / f"details_{v}.json").write_text(json.dumps(details, ensure_ascii=False, indent=1,
                                                               default=str), "utf-8")
        (out_dir / f"bericht_{v}.md").write_text(format_report(agg, title=f"{v}: {VARIANT_NAMES[v]}"), "utf-8")
    if isinstance(backend, CachedBackend) and isinstance(backend.inner, QueueBackend):
        pend = backend.inner.pending_dirs()
    elif isinstance(backend, QueueBackend):
        pend = backend.pending_dirs()
    else:
        pend = []
    if pend:
        log(f"{len(pend)} offene Aufträge in {args.queue}")
    (out_dir / "zusammenfassung.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1,
                                                             default=str), "utf-8")
    log(f"Fertig in {time.time() - t0:.0f} s. Bericht: {out_dir}")
    return 3 if any_pending else 0


if __name__ == "__main__":
    raise SystemExit(main())
