"""Erkennungs-Pipeline: Foto(s) → geprüfte LaTeX-Elemente mit Ampel.

Ablauf je Seite (Stufen werden über alle Seiten gebündelt, damit Aufträge parallel laufen):

1. Bildvorbereitung (Blatt, Entzerrung, Schatten, Raster weg, Qualitätswarnung) und
   Zerlegung in Zeilen-Regionen; Nahaufnahmen werden registriert.
2. Layout-Durchgang: Claude sieht die Seite mit nummerierten Kästen und ordnet zu
   (Text/Formel/durchgestrichen/Skizze/eingerahmt/Gruppen/Einschübe).
3. Mehrere unabhängige Transkriptions-Durchläufe (A, B, C) – jeder ein eigener
   Claude-Aufruf mit anderen Ausschnitten (bereinigt / Original mit Kontext / Schwarz-Weiß
   stärker vergrößert).
4. Konsens Zeichen für Zeichen; Uneinigkeit wird markiert, nicht geraten.
5. Prüf-Agent: erkanntes LaTeX wird gerendert und von einem weiteren, unabhängigen
   Claude-Aufruf optisch mit dem Foto verglichen.
6. Mathe-Plausibilität (nur Warnungen) und Ampel.

Das Backend kann ``None`` liefern (z. B. Warteschlange ohne Antwort) – dann bleibt die
Seite in der jeweiligen Stufe stehen (``PageResult.pending_stage``) und ein erneuter
Aufruf macht dort weiter (Ergebnisse werden über ``CachedBackend`` wiederverwendet).
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Optional, Sequence

import cv2
import numpy as np

from .. import vision
from ..latex import check_document, check_formula, consensus
from ..latex.normalize import resolve_markers
from ..types import BBox, Item, PaperInfo, PreparedPage, QualityReport, Region, UncertainSpan
from . import prompts
from .backend import Backend, VisionImage, VisionJob
from .confidence import Evidence, assess
from .render import LatexRenderer

PASS_VARIANTS: dict[str, tuple[str, float]] = {
    # Durchlauf -> (Ausschnitt-Variante, Ziel-Schrifthöhe in px)
    "A": ("tight", 40.0),
    "B": ("context", 32.0),
    "C": ("binar", 50.0),
    "O": ("original", 56.0),
}

TOKEN_BUDGET = 4700        # visuelle Tokens pro Bild (Claude: max. 4784, lange Kante max. 2576 px)
MAX_EDGE = 2576
CONTENT_KINDS = ("text", "formel", "nebenrechnung", "randnotiz", "einfuegung")
DEFAULT_LABEL_SYMBOLS = {r"\Omega_{H}", r"\Sigma_{t}", r"\phi_{t}", r"r_{+}", r"r_{-}"}


# --------------------------------------------------------------------------- Konfiguration

@dataclass
class PipelineConfig:
    passes: tuple[str, ...] = ("A", "B", "C")
    layout_pass: bool = True
    verify: bool = True
    plausibility: bool = True
    fullpage: bool = False                 # Basislinie: eine Transkription der ganzen Seite
    model: str = "opus"
    verify_model: Optional[str] = None
    effort: Optional[str] = None
    max_images_per_job: int = 16
    glossary: list[str] = field(default_factory=list)
    confusion_hints: list[str] = field(default_factory=list)
    sample_image: Optional[np.ndarray] = None   # Schriftprobe (aus der Kalibrierung)
    label_symbols: set[str] = field(default_factory=lambda: set(DEFAULT_LABEL_SYMBOLS))
    work_dir: Optional[Path] = None             # Ausschnitte für die Prüfansicht
    detect_page: bool = True
    # Optionale Zweitmeinung durch ein lokales, offenes Formel-Modell (siehe openmodels.py)
    local_model: Optional[str] = None           # z. B. "pix2text-mfr-1.5"; None = aus
    local_mode: str = "tiebreak"                # 'tiebreak': nur bei Uneinigkeit | 'vote': volle Stimme
    local_weight: float = 0.5
    local_model_dir: Optional[Path] = None


@dataclass
class PageInput:
    page_no: int
    path: Optional[Path] = None
    image: Optional[np.ndarray] = None
    closeups: list[np.ndarray] = field(default_factory=list)
    label: str = ""

    def __post_init__(self) -> None:
        if not self.label:
            self.label = f"Seite {self.page_no}"


@dataclass
class Unit:
    uid: int
    region_ids: list[int]
    bbox: BBox
    x_height: float
    layout_kind: str = "unbekannt"
    boxed: bool = False
    group: Optional[int] = None
    insert_after_region: Optional[int] = None


@dataclass
class PageWork:
    inp: PageInput
    prepared: Optional[PreparedPage] = None
    regions: list[Region] = field(default_factory=list)
    closeups: list[tuple[np.ndarray, np.ndarray]] = field(default_factory=list)
    layout: Optional[dict] = None
    units: list[Unit] = field(default_factory=list)
    passes: dict[str, dict[int, dict]] = field(default_factory=dict)
    fullpage: Optional[list[dict]] = None
    decided: dict[int, dict] = field(default_factory=dict)       # uid -> Konsens-Infos
    verify: dict[int, dict] = field(default_factory=dict)
    render_err: dict[int, str] = field(default_factory=dict)
    pending_stage: Optional[str] = None


@dataclass
class PageResult:
    page_no: int
    label: str
    items: list[Item]
    quality: Optional[QualityReport]
    paper: Optional[PaperInfo]
    pending_stage: Optional[str] = None
    continues_next_page: bool = False
    missing_areas: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- Bild-Helfer

def to_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 6])
    if not ok:
        raise ValueError("PNG-Kodierung fehlgeschlagen")
    return buf.tobytes()


def fit_token_budget(img: np.ndarray, budget: int = TOKEN_BUDGET, max_edge: int = MAX_EDGE) -> np.ndarray:
    """Verkleinert ein Bild so, dass Claude es nicht selbst herunterskalieren muss."""
    h, w = img.shape[:2]
    s = min(1.0, max_edge / max(h, w))
    while math.ceil(w * s / 28) * math.ceil(h * s / 28) > budget:
        s *= 0.97
    if s < 1.0:
        img = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    return img


def _union(boxes: Sequence[BBox]) -> BBox:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _to_gray3(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


def compose_pair(photo: np.ndarray, rendered: np.ndarray, *, max_w: int = 2400) -> np.ndarray:
    """Bildpaar für den Prüf-Agenten: oben FOTO, unten SATZ."""
    photo = _to_gray3(photo)
    rend = _to_gray3(rendered)
    # Satz etwa so hoch wie der Foto-Ausschnitt (ohne Kontextränder)
    target_h = max(30, int(photo.shape[0] * 0.75))
    s = target_h / rend.shape[0]
    rend = cv2.resize(rend, (max(1, int(rend.shape[1] * s)), target_h), interpolation=cv2.INTER_AREA)
    w = max(photo.shape[1], rend.shape[1]) + 20
    if w > max_w:
        k = max_w / w
        photo = cv2.resize(photo, (max(1, int(photo.shape[1] * k)), max(1, int(photo.shape[0] * k))),
                           interpolation=cv2.INTER_AREA)
        rend = cv2.resize(rend, (max(1, int(rend.shape[1] * k)), max(1, int(rend.shape[0] * k))),
                          interpolation=cv2.INTER_AREA)
        w = max_w
    band = 26

    def labeled(img: np.ndarray, label: str) -> np.ndarray:
        canvas = np.full((img.shape[0] + band, w, 3), 255, np.uint8)
        cv2.putText(canvas, label, (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (40, 40, 200), 2, cv2.LINE_AA)
        canvas[band:band + img.shape[0], 10:10 + img.shape[1]] = img
        return canvas

    sep = np.full((6, w, 3), 160, np.uint8)
    return np.vstack([labeled(photo, "FOTO"), sep, labeled(rend, "SATZ")])


# --------------------------------------------------------------------------- Pipeline

class Pipeline:
    def __init__(self, config: PipelineConfig, backend: Backend, *,
                 renderer: Optional[LatexRenderer] = None, log: Optional[Callable[[str], None]] = None,
                 prepared_cache: Optional[dict] = None):
        self.cfg = config
        self.backend = backend
        self.renderer = renderer or LatexRenderer()
        self.log = log or (lambda m: None)
        # Optionaler Zwischenspeicher für vorbereitete Seiten (z. B. bei mehreren Varianten)
        self.prepared_cache = prepared_cache
        self._local = None

    # ---------------------------------------------------------------- öffentliche API
    def run(self, pages: list[PageInput]) -> list[PageResult]:
        works = [PageWork(inp=p) for p in pages]
        for w in works:
            self._prepare(w)
        if self.cfg.fullpage:
            self._stage_fullpage(works)
            return [self._finalize_fullpage(w) for w in works]
        if self.cfg.layout_pass:
            self._stage_layout(works)
        for w in works:
            if w.pending_stage is None:
                w.units = self._build_units(w)
        self._stage_transcribe(works)
        for w in works:
            if w.pending_stage is None:
                self._decide(w)
        if self.cfg.verify:
            self._stage_verify(works)
        results = [self._finalize(w) for w in works]
        self._document_checks(results)
        self._merge_across_pages(results, works)
        return results

    # ---------------------------------------------------------------- Stufe 1: Vorbereitung
    def _prepare(self, w: PageWork) -> None:
        key = None
        if self.prepared_cache is not None:
            key = str(w.inp.path) if w.inp.path is not None else f"id{id(w.inp.image)}"
            hit = self.prepared_cache.get(key)
            if hit is not None:
                w.prepared, w.regions, w.closeups = hit
                return
        src = w.inp.image if w.inp.image is not None else w.inp.path
        w.prepared = vision.prepare_page(src, detect_page=self.cfg.detect_page)
        w.regions = vision.segment_regions(w.prepared)
        for cu in w.inp.closeups:
            H = vision.register_closeup(w.prepared, cu)
            if H is not None:
                w.closeups.append((cu, H))
        if key is not None:
            self.prepared_cache[key] = (w.prepared, w.regions, w.closeups)
        self.log(f"{w.inp.label}: {len(w.regions)} Regionen, Papier {w.prepared.paper.kind}")

    def _crop(self, w: PageWork, bbox: BBox, variant: str, target: float, x_height: float) -> np.ndarray:
        assert w.prepared is not None
        if w.closeups:
            img = vision.best_source_crop(w.prepared, w.closeups, bbox, variant, target_x_height=target,
                                          x_height=x_height)
        else:
            img = vision.crop_region(w.prepared, bbox, variant, target_x_height=target, x_height=x_height)
        return fit_token_budget(img)

    # ---------------------------------------------------------------- Stufe 2: Layout
    def _layout_job(self, w: PageWork) -> VisionJob:
        assert w.prepared is not None
        marked, _scale = vision.draw_marks(w.prepared, w.regions)
        marked = fit_token_budget(marked)
        return VisionJob(kind="layout", name=f"{w.inp.label}-layout", system=prompts.SYSTEM_LAYOUT,
                         text=prompts.layout_text(w.inp.label, len(w.regions)),
                         images=[VisionImage(f"{w.inp.label} mit nummerierten Kästen:", to_png(marked))],
                         schema=prompts.SCHEMA_LAYOUT, model=self.cfg.model, effort=self.cfg.effort)

    def _stage_layout(self, works: list[PageWork]) -> None:
        todo = [w for w in works if w.pending_stage is None and w.regions]
        jobs = [self._layout_job(w) for w in todo]
        for w, res in zip(todo, self.backend.run_many(jobs)):
            if res is None:
                w.pending_stage = "layout"
            else:
                w.layout = res

    def _build_units(self, w: PageWork) -> list[Unit]:
        by_id = {r.id: r for r in w.regions}
        entries: dict[int, dict] = {}
        if w.layout:
            for e in w.layout.get("bereiche", []):
                if isinstance(e, dict) and e.get("nr") in by_id:
                    entries[int(e["nr"])] = e
        parent: dict[int, int] = {}
        for rid, e in entries.items():
            tgt = e.get("gehoert_zu")
            if isinstance(tgt, int) and tgt in by_id and tgt != rid:
                parent[rid] = tgt

        def root(r: int) -> int:
            seen = set()
            while r in parent and r not in seen:
                seen.add(r)
                r = parent[r]
            return r

        members: dict[int, list[int]] = {}
        for r in w.regions:
            members.setdefault(root(r.id), []).append(r.id)
        units: list[Unit] = []
        for uid, (rid, mem) in enumerate(sorted(members.items(), key=lambda kv: min(kv[1])), start=1):
            e = entries.get(rid, {})
            boxes = [by_id[m].bbox for m in mem]
            xh = float(np.median([by_id[m].x_height for m in mem if by_id[m].x_height > 0] or [0.0]))
            kind = e.get("typ", "unbekannt")
            if not w.layout and by_id[rid].kind_hint == "skizze":
                kind = "unbekannt"
            gruppe = e.get("gruppe") if isinstance(e.get("gruppe"), int) else None
            ins = e.get("einfuegen_nach") if isinstance(e.get("einfuegen_nach"), int) else None
            units.append(Unit(uid=uid, region_ids=sorted(mem), bbox=_union(boxes), x_height=xh,
                              layout_kind=kind, boxed=bool(e.get("eingerahmt", False)), group=gruppe,
                              insert_after_region=ins))
        return units

    # ---------------------------------------------------------------- Stufe 3: Transkription
    def _hints(self) -> str:
        return prompts.hints_block(self.cfg.glossary, self.cfg.confusion_hints,
                                   has_sample_image=self.cfg.sample_image is not None)

    def _transcribe_jobs(self, w: PageWork, pass_name: str) -> list[tuple[VisionJob, list[int]]]:
        variant, target = PASS_VARIANTS[pass_name]
        units = [u for u in w.units if u.layout_kind not in ("leer", "pfeil", "skizze")]
        out: list[tuple[VisionJob, list[int]]] = []
        n = self.cfg.max_images_per_job
        for start in range(0, len(units), n):
            chunk = units[start:start + n]
            imgs: list[VisionImage] = []
            if self.cfg.sample_image is not None:
                imgs.append(VisionImage("Schriftprobe (nicht transkribieren):",
                                        to_png(fit_token_budget(self.cfg.sample_image))))
            for u in chunk:
                crop = self._crop(w, u.bbox, variant, target, u.x_height)
                imgs.append(VisionImage(f"Nummer {u.uid}:", to_png(crop)))
            part = f" (Teil {start // n + 1})" if len(units) > n else ""
            job = VisionJob(kind="transkription", name=f"{w.inp.label}-transkription-{pass_name}{part}",
                            system=prompts.SYSTEM_TRANSKRIPTION,
                            text=prompts.transkription_text(w.inp.label, pass_name, len(chunk), self._hints()),
                            images=imgs, schema=prompts.SCHEMA_TRANSKRIPTION, model=self.cfg.model,
                            effort=self.cfg.effort, meta={"uids": [u.uid for u in chunk]})
            out.append((job, [u.uid for u in chunk]))
        return out

    def _stage_transcribe(self, works: list[PageWork]) -> None:
        batch: list[tuple[PageWork, str, VisionJob, list[int]]] = []
        for w in works:
            if w.pending_stage is not None:
                continue
            for p in self.cfg.passes:
                for job, uids in self._transcribe_jobs(w, p):
                    batch.append((w, p, job, uids))
        results = self.backend.run_many([b[2] for b in batch])
        for (w, p, _job, uids), res in zip(batch, results):
            if res is None:
                w.pending_stage = "transkription"
                continue
            got = {int(z["nr"]): z for z in res.get("zeilen", []) if isinstance(z, dict) and "nr" in z}
            dst = w.passes.setdefault(p, {})
            for uid in uids:
                dst[uid] = got.get(uid, {"nr": uid, "typ": "leer", "latex": "", "fehlt": True})
        if self.cfg.local_model:
            self._run_local(works)

    def _run_local(self, works: list[PageWork]) -> None:
        """Zweitmeinung: lokales Formel-Modell liest die Formel-Ausschnitte (Bilder bleiben lokal)."""
        from .openmodels import get_model
        if self._local is None:
            kw = {"model_dir": self.cfg.local_model_dir} if self.cfg.local_model_dir else {}
            self._local = get_model(self.cfg.local_model, **kw)
        for w in works:
            if w.pending_stage is not None:
                continue
            units = [u for u in w.units if u.layout_kind in ("formel", "nebenrechnung", "einfuegung", "unbekannt")]
            if not units:
                continue
            crops = [self._crop(w, u.bbox, "tight", 40.0, u.x_height) for u in units]
            outs = self._local.recognize(crops)
            w.passes["M"] = {u.uid: {"nr": u.uid, "typ": "formel", "latex": o} for u, o in zip(units, outs)}

    # ---------------------------------------------------------------- Stufe 4: Konsens
    def _decide(self, w: PageWork) -> None:
        for u in w.units:
            if u.layout_kind in ("leer", "pfeil"):
                continue
            if u.layout_kind == "skizze":
                w.decided[u.uid] = {"kind": "skizze", "text": "", "cons": None}
                continue
            entries = [w.passes[p][u.uid] for p in self.cfg.passes if u.uid in w.passes.get(p, {})]
            types = [e.get("typ", "leer") for e in entries]
            votes: dict[str, float] = {}
            for t in types:
                votes[t] = votes.get(t, 0) + 1.0
            lk = u.layout_kind
            if lk in ("text", "formel", "durchgestrichen", "skizze"):
                votes[lk] = votes.get(lk, 0) + 0.9      # Layout zählt fast wie ein Durchlauf
            elif lk in ("nebenrechnung", "einfuegung"):
                votes["formel"] = votes.get("formel", 0) + 0.3
            ctype = max(votes, key=lambda k: (votes[k], k == "formel")) if votes else "leer"
            type_dis = len({t for t in types if t != "leer"} | ({lk} if lk in ("text", "formel", "durchgestrichen") else set())) > 1
            if ctype == "leer":
                if any(e.get("latex", "").strip() for e in entries):
                    ctype = "formel" if types.count("formel") >= types.count("text") else "text"
                    type_dis = True
                else:
                    continue
            mode = "text" if ctype == "text" else "math"
            cands = [e.get("latex", "") or "" for e in entries if e.get("typ") not in ("leer", "skizze")]
            cands = [c for c in cands if c.strip()] or [e.get("latex", "") or "" for e in entries]
            cons = consensus(cands, mode=mode) if cands else None
            m = w.passes.get("M", {}).get(u.uid)
            if cons is not None and m and ctype == "formel" and (m.get("latex") or "").strip() and \
                    (self.cfg.local_mode == "vote" or cons.level == "uneinig"):
                cons2 = consensus(cands + [m["latex"]], mode=mode,
                                  weights=[1.0] * len(cands) + [self.cfg.local_weight])
                if cons2.chosen_index < len(cands):          # nie den Text des lokalen Modells übernehmen
                    if self.cfg.local_mode != "vote":
                        cons2.level = cons.level             # Stichentscheid ändert die Ampel nicht
                    cons = cons2
            boxed_votes = [bool(e.get("eingerahmt", False)) for e in entries] + ([u.boxed] if w.layout else [])
            boxed = sum(boxed_votes) * 2 > len(boxed_votes) if boxed_votes else False
            w.decided[u.uid] = {
                "kind": ctype, "text": cons.text if cons else "", "cons": cons, "type_dis": type_dis,
                "self_unsure": sum(1 for e in entries if e.get("unsicher")), "boxed": boxed,
                "raw": {p: w.passes[p][u.uid].get("latex", "") for p in (*self.cfg.passes, "M")
                        if u.uid in w.passes.get(p, {})},
            }

    # ---------------------------------------------------------------- Stufe 5: Prüf-Agent
    def _verify_jobs(self, w: PageWork) -> list[tuple[VisionJob, list[int]]]:
        to_check = [(u, w.decided[u.uid]) for u in w.units
                    if u.uid in w.decided and w.decided[u.uid]["kind"] in ("text", "formel") and
                    w.decided[u.uid]["text"].strip()]
        rendered = self.renderer.render_many([(d["kind"], d["text"]) for _u, d in to_check])
        pairs: list[tuple[int, np.ndarray]] = []
        for (u, _d), rr in zip(to_check, rendered):
            if rr.image is None:
                w.render_err[u.uid] = rr.error or "unbekannt"
                continue
            photo = self._crop(w, u.bbox, "original", 40.0, u.x_height)
            pairs.append((u.uid, fit_token_budget(compose_pair(photo, rr.image))))
        out = []
        n = self.cfg.max_images_per_job
        for start in range(0, len(pairs), n):
            chunk = pairs[start:start + n]
            part = f" (Teil {start // n + 1})" if len(pairs) > n else ""
            job = VisionJob(kind="pruefung", name=f"{w.inp.label}-pruefung{part}", system=prompts.SYSTEM_PRUEFUNG,
                            text=prompts.pruefung_text(w.inp.label, len(chunk)),
                            images=[VisionImage(f"Paar {uid}:", to_png(img)) for uid, img in chunk],
                            schema=prompts.SCHEMA_PRUEFUNG, model=self.cfg.verify_model or self.cfg.model,
                            effort=self.cfg.effort, meta={"uids": [uid for uid, _ in chunk]})
            out.append((job, [uid for uid, _ in chunk]))
        return out

    def _stage_verify(self, works: list[PageWork]) -> None:
        batch: list[tuple[PageWork, VisionJob, list[int]]] = []
        for w in works:
            if w.pending_stage is not None:
                continue
            for job, uids in self._verify_jobs(w):
                batch.append((w, job, uids))
        results = self.backend.run_many([b[1] for b in batch])
        for (w, _job, uids), res in zip(batch, results):
            if res is None:
                w.pending_stage = "pruefung"
                continue
            got = {int(p["nr"]): p for p in res.get("paare", []) if isinstance(p, dict) and "nr" in p}
            for uid in uids:
                if uid in got:
                    w.verify[uid] = got[uid]

    # ---------------------------------------------------------------- Stufe 6: Ergebnis
    def _finalize(self, w: PageWork) -> PageResult:
        prep = w.prepared
        res = PageResult(page_no=w.inp.page_no, label=w.inp.label, items=[],
                         quality=prep.quality if prep else None, paper=prep.paper if prep else None,
                         pending_stage=w.pending_stage)
        if w.layout:
            res.continues_next_page = bool(w.layout.get("fortsetzung_folgeseite", False))
            res.missing_areas = [str(x) for x in w.layout.get("fehlende_bereiche", []) or []]
        if w.pending_stage is not None:
            return res
        region_to_unit = {rid: u.uid for u in w.units for rid in u.region_ids}
        for u in w.units:
            d = w.decided.get(u.uid)
            if d is None:
                continue
            iid = f"s{w.inp.page_no}-z{u.uid:02d}"
            kind = d["kind"]
            if u.layout_kind in ("nebenrechnung", "randnotiz", "einfuegung") and kind in ("text", "formel"):
                role = u.layout_kind
            else:
                role = kind
            item = Item(id=iid, page=w.inp.page_no, kind=role if role in (
                "text", "formel", "nebenrechnung", "randnotiz", "skizze", "durchgestrichen", "einfuegung")
                else "formel", latex=d["text"], bbox=u.bbox, region_ids=list(u.region_ids))
            item.boxed = bool(d.get("boxed"))
            if u.group is not None:
                item.group = f"s{w.inp.page_no}-g{u.group}"
            if u.insert_after_region is not None and u.insert_after_region in region_to_unit:
                item.insert_after = f"s{w.inp.page_no}-z{region_to_unit[u.insert_after_region]:02d}"
            item.passes = dict(d.get("raw", {}))
            if self.cfg.work_dir is not None and prep is not None:
                item.crop_path = self._save_crop(w, u, iid)
            if kind in ("skizze", "durchgestrichen"):
                item.confidence = "gelb" if d.get("type_dis") else "gruen"
                if d.get("type_dis"):
                    item.reasons.append("Unklar, ob durchgestrichen bzw. Skizze")
                res.items.append(item)
                continue
            cons = d["cons"]
            ev = Evidence(n_passes=len(self.cfg.passes))
            if cons is not None:
                ev.level = cons.level
                ev.illegible = bool(getattr(cons, "illegible", False)) or "\\unleserlich" in d["text"]
                ev.minority_readings = list(cons.alternatives)
                item.alternatives = list(cons.alternatives)
                item.uncertain_spans = [s if isinstance(s, UncertainSpan) else UncertainSpan(*s)
                                        for s in cons.uncertain_spans]
            ev.unsure_markers = d["text"].count("\\unsicher")
            ev.self_unsure = int(d.get("self_unsure", 0))
            ev.type_disagreement = bool(d.get("type_dis"))
            if u.uid in w.render_err:
                ev.render_error = w.render_err[u.uid]
            if self.cfg.verify and u.uid in w.verify:
                v = w.verify[u.uid]
                ev.verify_ok = bool(v.get("stimmt", True))
                for a in v.get("abweichungen", []) or []:
                    if not isinstance(a, dict):
                        continue
                    txt = f"Foto „{a.get('foto', '?')}“ statt „{a.get('satz', '?')}“"
                    if a.get("wo"):
                        txt += f" ({a['wo']})"
                    (ev.verify_sure_diffs if a.get("sicher", True) else ev.verify_unsure_diffs).append(txt)
                if ev.verify_ok and (ev.verify_sure_diffs or ev.verify_unsure_diffs):
                    ev.verify_ok = False
            if self.cfg.plausibility and kind == "formel" and d["text"].strip():
                # erste Lesart der Unsicher-Kästen prüfen, damit die Warntexte lesbar bleiben
                ws = check_formula(resolve_markers(d["text"]), label_symbols=self.cfg.label_symbols)
                item.warnings = [x.message for x in ws]
                ev.plausibility = list(item.warnings)
            item.confidence, item.reasons = assess(ev, use_plausibility=self.cfg.plausibility)
            res.items.append(item)
        return res

    def _save_crop(self, w: PageWork, u: Unit, iid: str) -> str:
        assert self.cfg.work_dir is not None
        d = Path(self.cfg.work_dir) / f"seite{w.inp.page_no:03d}"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{iid}.png"
        if not p.exists():
            img = self._crop(w, u.bbox, "original", 44.0, u.x_height)
            cv2.imwrite(str(p), img)
        return str(p)

    def _document_checks(self, results: list[PageResult]) -> None:
        if not self.cfg.plausibility:
            return
        formulas = [(r, it) for r in results for it in r.items if it.kind == "formel" and it.latex.strip()]
        if not formulas:
            return
        warns = check_document([resolve_markers(it.latex) for _r, it in formulas], glossary=self.cfg.glossary)
        for (_r, it), ws in zip(formulas, warns):
            new = [x.message for x in ws if x.message not in it.warnings]
            if new:
                it.warnings.extend(new)
                if it.confidence == "gruen":
                    it.confidence = "gelb"
                it.reasons.append("Plausibilität: " + "; ".join(new[:2]))

    def _merge_across_pages(self, results: list[PageResult], works: list[PageWork]) -> None:
        """Formeln, die über zwei Seiten gehen, als eine Gruppe zusammenfassen."""
        for i in range(len(results) - 1):
            r, nxt = results[i], results[i + 1]
            if not r.continues_next_page:
                continue
            last = next((it for it in reversed(r.items) if it.kind == "formel"), None)
            first = next((it for it in nxt.items if it.kind in ("formel", "text")), None)
            if last is None or first is None or first.kind != "formel":
                continue
            gid = last.group or f"s{r.page_no}-seitenumbruch"
            last.group = gid
            first.group = gid
            first.reasons.append(f"Fortsetzung der Formel von {r.label}")

    # ---------------------------------------------------------------- Basislinie: ganze Seite
    def _stage_fullpage(self, works: list[PageWork]) -> None:
        jobs = []
        for w in works:
            assert w.prepared is not None
            img = fit_token_budget(w.prepared.rectified)
            jobs.append(VisionJob(kind="ganzseite", name=f"{w.inp.label}-ganzseite",
                                  system=prompts.SYSTEM_TRANSKRIPTION,
                                  text=prompts.ganzseite_text(w.inp.label, self._hints()),
                                  images=[VisionImage(f"{w.inp.label}:", to_png(img))],
                                  schema=prompts.SCHEMA_GANZSEITE, model=self.cfg.model, effort=self.cfg.effort))
        for w, res in zip(works, self.backend.run_many(jobs)):
            if res is None:
                w.pending_stage = "ganzseite"
            else:
                w.fullpage = [z for z in res.get("zeilen", []) if isinstance(z, dict)]

    def _finalize_fullpage(self, w: PageWork) -> PageResult:
        prep = w.prepared
        res = PageResult(page_no=w.inp.page_no, label=w.inp.label, items=[],
                         quality=prep.quality if prep else None, paper=prep.paper if prep else None,
                         pending_stage=w.pending_stage)
        if w.fullpage is None:
            return res
        h, wd = prep.rectified.shape[:2] if prep is not None else (0, 0)
        for i, z in enumerate(w.fullpage, start=1):
            typ = z.get("typ", "formel")
            if typ == "leer":
                continue
            it = Item(id=f"s{w.inp.page_no}-z{i:02d}", page=w.inp.page_no,
                      kind=typ if typ in ("text", "formel", "durchgestrichen", "skizze") else "formel",
                      latex=z.get("latex", ""), bbox=(0, 0, wd, h), confidence="gelb",
                      reasons=["Ganzseiten-Erkennung ohne Gegenprüfung"])
            it.boxed = bool(z.get("eingerahmt", False))
            res.items.append(it)
        return res


def items_to_blocks(items: list[Item]) -> list[dict]:
    """Pipeline-Ergebnis → Blöcke für die Auswertung (in Lesereihenfolge, Einschübe einsortiert)."""
    out = []
    for it in order_items(items):
        if it.kind == "durchgestrichen":
            continue
        if it.kind == "skizze":
            out.append({"kind": "skizze", "latex": "", "boxed": False, "confidence": it.confidence})
            continue
        kind = "text" if it.kind in ("text", "randnotiz") else "formel"
        out.append({"kind": kind, "latex": it.latex, "boxed": it.boxed, "confidence": it.confidence,
                    "group": it.group})
    return out


def order_items(items: list[Item]) -> list[Item]:
    """Lesereihenfolge; Einschübe („hier einfügen“) wandern hinter ihr Ziel."""
    base = [it for it in items if not it.insert_after]
    inserts = [it for it in items if it.insert_after]
    for ins in inserts:
        idx = next((i for i, it in enumerate(base) if it.id == ins.insert_after), None)
        if idx is None:
            base.append(ins)
        else:
            base.insert(idx + 1, ins)
    return base


def job_fingerprint(jobs: Sequence[VisionJob]) -> str:
    h = hashlib.sha256()
    for j in jobs:
        h.update(j.key().encode())
    return h.hexdigest()[:12]
