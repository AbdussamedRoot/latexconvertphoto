"""Ende-zu-Ende-Test der Erkennungs-Pipeline mit vorgegebenen Antworten (ohne Claude)."""
import shutil

import cv2
import numpy as np
import pytest

from notiz2paper.recognize.backend import ReplayBackend
from notiz2paper.recognize.pipeline import PageInput, Pipeline, PipelineConfig, items_to_blocks

LINES = ["a = b + c", "x^2 - y = 0", "E = m c^2", "F = m a", "p = m v"]


def _page() -> np.ndarray:
    """Einfache 'Notizseite': weißes Blatt auf dunklem Tisch, fünf Zeilen Schrift."""
    page = np.full((1400, 1000, 3), 250, np.uint8)
    for i, t in enumerate(LINES):
        cv2.putText(page, t, (120, 220 + i * 200), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 2.2, (30, 30, 30), 4,
                    cv2.LINE_AA)
    photo = np.full((1700, 1300, 3), (60, 70, 80), np.uint8)
    photo[150:1550, 150:1150] = page
    return photo


def _responder(answers_by_pass):
    def respond(job):
        if job.kind == "layout":
            return {"bereiche": [{"nr": i, "typ": "formel", "eingerahmt": False} for i in range(1, 60)],
                    "fortsetzung_folgeseite": False, "fehlende_bereiche": []}
        if job.kind == "transkription":
            p = job.name.split("transkription-")[1][0]
            return {"zeilen": [{"nr": uid, "typ": "formel", "eingerahmt": False,
                                "latex": answers_by_pass(p, uid), "unsicher": False}
                               for uid in job.meta["uids"]]}
        if job.kind == "pruefung":
            return {"paare": [{"nr": uid, "stimmt": True, "abweichungen": []} for uid in job.meta["uids"]]}
        if job.kind == "ganzseite":
            return {"zeilen": [{"typ": "formel", "latex": "a = b", "eingerahmt": False}]}
        return None
    return respond


def _answers(p, uid):
    if uid == 1:
        return "a = b + c" if p in ("A", "B") else "a = b + e"   # Mehrheit, nicht einig
    if uid == 2:
        return {"A": "x^{2} - y = 0", "B": "x^{2} - g = 0", "C": "x_{2} - q = 0"}[p]  # uneinig
    return f"z_{{{uid}}} = 1"


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex nicht installiert")
def test_pipeline_three_passes_consensus_and_traffic_light(tmp_path):
    backend = ReplayBackend(_responder(_answers))
    cfg = PipelineConfig(passes=("A", "B", "C"), verify=True, plausibility=True, work_dir=tmp_path)
    res = Pipeline(cfg, backend).run([PageInput(page_no=1, image=_page())])
    assert len(res) == 1 and res[0].pending_stage is None
    items = res[0].items
    assert len(items) >= 4, [it.latex for it in items]
    by_uid = {it.id: it for it in items}
    first, second = by_uid["s1-z01"], by_uid["s1-z02"]
    assert first.latex.replace(" ", "") .startswith("a=b+")
    assert first.confidence in ("gelb", "rot")
    assert second.confidence == "rot"
    # einstimmige, geprüfte Zeilen sind grün
    assert any(it.confidence == "gruen" for it in items)
    # jede Stufe hat Aufträge erzeugt; Prüfung nur für gesetzte Zeilen
    kinds = [j.kind for j in backend.seen]
    assert kinds.count("layout") == 1 and kinds.count("transkription") == 3 and "pruefung" in kinds
    # Ausschnitte für die Prüfansicht wurden gespeichert
    assert all(it.crop_path and (tmp_path / "seite001").exists() for it in items)
    blocks = items_to_blocks(items)
    assert all(b["kind"] == "formel" for b in blocks)


def test_pending_queue_stops_at_stage():
    backend = ReplayBackend(lambda job: None)
    res = Pipeline(PipelineConfig(), backend).run([PageInput(page_no=1, image=_page())])
    assert res[0].pending_stage == "layout" and res[0].items == []


def test_jobs_are_deterministic():
    """Gleiche Seite → gleiche Auftrags-Schlüssel (wichtig für Cache und Warteschlange)."""
    img = _page()
    keys = []
    for _ in range(2):
        b = ReplayBackend(_responder(_answers))
        Pipeline(PipelineConfig(verify=False), b).run([PageInput(page_no=1, image=img.copy())])
        keys.append([j.key() for j in b.seen])
    assert keys[0] == keys[1]
