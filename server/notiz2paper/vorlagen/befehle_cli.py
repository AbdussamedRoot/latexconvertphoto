"""Befehle ``n2p vorlagen …`` und ``n2p klassen …``."""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def _optionen(liste: list[str]) -> dict:
    out = {}
    for s in liste:
        k, _, v = s.partition("=")
        if v.lower() in ("true", "ja"):
            out[k] = True
        elif v.lower() in ("false", "nein"):
            out[k] = False
        elif v.isdigit():
            out[k] = int(v)
        else:
            out[k] = v
    return out


def cmd_liste(args) -> int:
    from . import alle_vorlagen
    from .katalog import KATEGORIEN
    for v in alle_vorlagen():
        print(f"{KATEGORIEN.get(v.kategorie, v.kategorie):<18} {v.id:<16} {v.name}")
        for var in v.varianten():
            print(f"{'':<18} {'':<16}   · {var['id']}: {var['name']}")
    return 0


def _test_eine(v, var, ziel: Path):
    from ..dokument import Layout
    from .beispiel import beispiel_dokument
    from .kompilieren import kompilieren
    from .rendern import rendern
    d = ziel / f"{v.id}_{var['id']}"
    p = rendern(beispiel_dokument(v.manifest.get("beispiel_sprache", "de"), v.beispiel), Layout(v.id, var["id"]), d)
    return p, kompilieren(d, engine=p.engine)


def cmd_test(args) -> int:
    from . import alle_vorlagen
    nur = {x for x in args.nur.split(",") if x}
    jobs = [(v, var) for v in alle_vorlagen() for var in v.varianten() if not nur or v.id in nur]
    ziel = Path(args.aus) if args.aus else Path(tempfile.mkdtemp(prefix="n2p-vorlagentest-"))
    t0, fehler = time.time(), 0
    with ThreadPoolExecutor(args.parallel) as ex:
        for (v, var), (p, e) in zip(jobs, ex.map(lambda j: _test_eine(j[0], j[1], ziel), jobs)):
            fehler += not e.ok
            zeile = f"{'OK    ' if e.ok else 'FEHLER'} {v.id}/{var['id']}  ({e.seiten} S., {e.dauer_s:.0f} s)"
            print(zeile)
            for m in e.fehler[:3]:
                print(f"         Zeile {m.zeile}: {m.erklaerung}")
    print(f"{len(jobs) - fehler}/{len(jobs)} Varianten fehlerfrei in {time.time() - t0:.0f} s. Ordner: {ziel}")
    return 1 if fehler else 0


def cmd_vorschau(args) -> int:
    from .vorschau import VORSCHAU_DIR, vorschau_erzeugen
    res = vorschau_erzeugen(Path(args.aus) if args.aus else VORSCHAU_DIR,
                            nur={x for x in args.nur.split(",") if x} or None, gross=args.gross)
    print(f"{sum(r['ok'] for r in res)}/{len(res)} Vorschauen erzeugt.")
    return 0 if all(r["ok"] for r in res) else 1


def cmd_eigene(args) -> int:
    from .eigene import eigene_vorlage_anlegen
    r = eigene_vorlage_anlegen([Path(d) for d in args.dateien], args.name)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") else 1


def cmd_setzen(args) -> int:
    from ..dokument import Dokument, Layout
    from . import vorlage as _vorlage
    from .kompilieren import kompilieren
    from .rendern import rendern
    from .zaehlen import pruefen, statistik
    dok = Dokument.laden(Path(args.dokument))
    lay = Layout(args.vorlage, args.variante, _optionen(args.option))
    p = rendern(dok, lay, Path(args.aus), bildbasis=Path(args.dokument).resolve().parent)
    e = kompilieren(p.ordner, engine=p.engine)
    print(f"{'Fertig' if e.ok else 'Fehler'}: {e.pdf or '-'} ({e.seiten} Seiten, {e.dauer_s:.1f} s)")
    for m in e.meldungen:
        print(f"  [{m.art}] Zeile {m.zeile}{' (Block ' + m.block + ')' if m.block else ''}: {m.erklaerung}")
    for w in p.warnungen + pruefen(statistik(dok), _vorlage(args.vorlage).limits(p.optionen)):
        print("  [hinweis]", w)
    return 0 if e.ok else 1


def cmd_klassen_pruefen(args) -> int:
    from .klassen import pruefen
    for e in pruefen(online=not args.offline):
        lok = e["lokal"] or {}
        print(f"{e['name']:<12} {e['status']:<10} {lok.get('datum') or '':<11} {lok.get('version') or '':<8} {e['hinweis']}")
    return 0


def cmd_klassen_holen(args) -> int:
    from .klassen import REGISTER, holen
    namen = [n for n, k in REGISTER.items() if k.art == "verlag"] if args.namen == ["alle"] else args.namen
    ok = True
    for n in namen:
        r = holen(n)
        ok &= bool(r.get("ok"))
        print(f"{n}: " + (f"geladen nach {r['ordner']} ({', '.join(r['dateien'])})" if r.get("ok") else r.get("fehler", "")))
    return 0 if ok else 1


def registrieren(sub: argparse._SubParsersAction) -> None:
    v = sub.add_parser("vorlagen", help="Vorlagen: Liste, Test, Vorschau, eigene Vorlage, Dokument setzen")
    vs = v.add_subparsers(dest="aktion", required=True)
    vs.add_parser("liste", help="alle Vorlagen und Varianten").set_defaults(func=cmd_liste)
    t = vs.add_parser("test", help="jede Variante mit Beispielinhalt kompilieren")
    t.add_argument("--nur", default="", help="nur diese Vorlagen (Komma-getrennt)")
    t.add_argument("--aus", default=None)
    t.add_argument("--parallel", type=int, default=4)
    t.set_defaults(func=cmd_test)
    p = vs.add_parser("vorschau", help="Vorschaubilder für die Galerie erzeugen")
    p.add_argument("--nur", default="")
    p.add_argument("--aus", default=None)
    p.add_argument("--gross", action="store_true", help="auch ganzseitige Vorschauen")
    p.set_defaults(func=cmd_vorschau)
    e = vs.add_parser("eigene", help="eigene Vorlage aus .tex/.cls/.sty anlegen")
    e.add_argument("dateien", nargs="+")
    e.add_argument("--name", required=True)
    e.set_defaults(func=cmd_eigene)
    s = vs.add_parser("setzen", help="Dokument (JSON) mit einer Vorlage setzen und kompilieren")
    s.add_argument("dokument")
    s.add_argument("--vorlage", required=True)
    s.add_argument("--variante", default=None)
    s.add_argument("--option", action="append", default=[], help="z. B. --option journal=prl")
    s.add_argument("--aus", required=True)
    s.set_defaults(func=cmd_setzen)
    k = sub.add_parser("klassen", help="LaTeX-Klassen prüfen und offizielle Verlagsklassen laden")
    ks = k.add_subparsers(dest="aktion", required=True)
    kp = ks.add_parser("pruefen", help="installierte Versionen mit CTAN/Verlag vergleichen")
    kp.add_argument("--offline", action="store_true")
    kp.set_defaults(func=cmd_klassen_pruefen)
    kh = ks.add_parser("holen", help="Verlagsklasse(n) laden: jheppub, iop, sn-jnl oder alle")
    kh.add_argument("namen", nargs="+")
    kh.set_defaults(func=cmd_klassen_holen)
