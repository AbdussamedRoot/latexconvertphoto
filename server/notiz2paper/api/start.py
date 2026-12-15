"""Befehle ``n2p server``, ``n2p koppeln`` und ``n2p geraete``."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

STANDARD_PORT = 8443


def _home(args) -> Path:
    from ..orte import home
    return Path(args.home) if getattr(args, "home", None) else home()


def _qr_zeigen(sdir: Path, port: int, fp: str, hosts: list[str], name: str) -> None:
    from .sicherheit import Kopplung, qr_ausgeben, qr_inhalt
    code = Kopplung(sdir).neu()
    text = qr_inhalt(name=name, port=port, hosts=hosts, fp=fp, code=code)
    png = sdir / "kopplung.png"
    print("\nHandy koppeln: In der App „Mit PC verbinden“ tippen und diesen QR-Code scannen:\n")
    qr_ausgeben(text, png)
    print(f"\n  Falls der QR-Code im Fenster nicht lesbar ist: {png} öffnen.")
    print(f"  Code zum Abtippen: {code}   (10 Minuten gültig, nur einmal verwendbar)")
    print(f"  Adresse(n): {', '.join(hosts) or '–'}   Port: {port}")
    print(f"  Zertifikat-Fingerabdruck: {fp[:16]}…{fp[-8:]}\n")


def cmd_server(args: argparse.Namespace) -> int:
    import uvicorn

    from .app import _pc_name, app_erstellen
    from .sicherheit import Geraete, lokale_adressen, zertifikat

    home = _home(args)
    sdir = home / "server"
    cert, key, fp = zertifikat(sdir)
    hosts = lokale_adressen()
    name = _pc_name()
    (sdir / "laufend.json").write_text(json.dumps({"port": args.port, "hosts": hosts, "fp": fp, "pid": os.getpid(),
                                                   "name": name}), "utf-8")
    print(f"Notiz2Paper-Server auf „{name}“, Port {args.port} (verschlüsselt, nur gekoppelte Handys).")
    if not any(h.startswith("100.") for h in hosts):
        print("  Tipp für unterwegs: Tailscale installieren und auf PC und Handy anmelden (siehe README).")
    if sys.platform.startswith("win"):
        print("  Windows fragt beim ersten Start nach der Firewall: „Private Netzwerke“ erlauben.")
    if args.koppeln or not Geraete(sdir).liste():
        _qr_zeigen(sdir, args.port, fp, hosts, name)
    else:
        print("  Weiteres Handy koppeln: in einem zweiten Fenster `n2p koppeln` ausführen.")
    print("Beenden mit Strg+C.\n")
    app = app_erstellen(home, name=name)
    uvicorn.run(app, host=args.host, port=args.port, ssl_keyfile=str(key), ssl_certfile=str(cert),
                log_level="warning", timeout_keep_alive=30)
    return 0


def cmd_koppeln(args: argparse.Namespace) -> int:
    from .app import _pc_name
    from .sicherheit import lokale_adressen, zertifikat
    sdir = _home(args) / "server"
    _, _, fp = zertifikat(sdir)
    laufend = sdir / "laufend.json"
    port = args.port
    if laufend.exists() and port is None:
        port = json.loads(laufend.read_text("utf-8")).get("port")
    _qr_zeigen(sdir, port or STANDARD_PORT, fp, lokale_adressen(), _pc_name())
    if not laufend.exists():
        print("Hinweis: Der Server läuft noch nicht – starte ihn mit `n2p server`.")
    return 0


def cmd_geraete(args: argparse.Namespace) -> int:
    import datetime as dt

    from .sicherheit import Geraete
    g = Geraete(_home(args) / "server")
    if args.entfernen:
        ok = g.entfernen(args.entfernen)
        print("Entfernt." if ok else "Kein Gerät mit dieser ID.")
        return 0 if ok else 1
    liste = g.liste()
    if not liste:
        print("Noch kein Handy gekoppelt.")
    for x in liste:
        zuletzt = dt.datetime.fromtimestamp(x.get("zuletzt", 0)).strftime("%d.%m.%Y %H:%M")
        print(f"  {x['id']}  {x['name']}  (zuletzt {zuletzt})")
    return 0


def registrieren(sub: argparse._SubParsersAction) -> None:
    s = sub.add_parser("server", help="Server für die App starten (WLAN/Tailscale, verschlüsselt)")
    s.add_argument("--port", type=int, default=STANDARD_PORT)
    s.add_argument("--host", default="0.0.0.0", help="Schnittstelle (Standard: alle)")
    s.add_argument("--koppeln", action="store_true", help="QR-Code zum Koppeln auch dann zeigen, wenn schon "
                                                          "ein Handy gekoppelt ist")
    s.set_defaults(func=cmd_server)
    k = sub.add_parser("koppeln", help="neuen QR-Code zum Koppeln eines Handys anzeigen")
    k.add_argument("--port", type=int, default=None)
    k.set_defaults(func=cmd_koppeln)
    g = sub.add_parser("geraete", help="gekoppelte Handys anzeigen oder entfernen")
    g.add_argument("--entfernen", metavar="ID", default=None)
    g.set_defaults(func=cmd_geraete)
