"""Exakt-Quote nach Herkunft der Formel (Physik-Bank / MathWriting).

Aufruf (im Ordner server/):  PYTHONPATH=. python3 ../docs/messungen/phase1/skripte/analyse_herkunft.py <auswertungsordner> ../testdaten/synthetisch
"""
import collections, json, sys
from pathlib import Path
from notiz2paper.eval import metrics as M

aus, daten = Path(sys.argv[1]), Path(sys.argv[2])
key = lambda s: "".join(M._toks(s.replace("&", ""), "math"))
herk = {}
for f in sorted(daten.glob("s*.json")):
    for b in json.load(open(f))["bloecke"]:
        if b.get("typ") in ("formel", "eingerahmt") and b.get("latex"):
            for ln in b["latex"].split("\\\\"):
                herk[(f.stem, key(ln))] = b.get("herkunft")
for v in sys.argv[3:] or ["V1", "V2", "V3", "V4"]:
    c, e = collections.Counter(), collections.Counter()
    for pg in json.load(open(aus / f"details_{v}.json")):
        for p in pg["score"]["pairs"]:
            if p["gt"] is not None:
                h = herk.get((pg["seite"], key(p["gt"])), "?")
                c[h] += 1; e[h] += p["exact"]
    print(v, {h: f"{e[h]}/{c[h]}" for h in c})
