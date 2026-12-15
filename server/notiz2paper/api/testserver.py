"""Nur für automatische Tests der App: echter Server (TLS, Kopplung, Vorlagen, LaTeX), aber die
Erkennung kommt aus einem festen Ersatz-Backend statt von Claude.

    python -m notiz2paper.api.testserver --port 18555 --home /tmp/n2p-test

Gibt als erste Zeile den QR-Inhalt (JSON) aus, damit der Test koppeln kann.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

LESARTEN = {
    1: {"A": r"f(r) = 1 - \frac{2M}{r}", "B": r"f(r) = 1 - \frac{2M}{r}", "C": r"f(r) = 1 - \frac{2M}{r}"},
    2: {"A": r"\kappa = \frac{1}{2} f'(r_{+})", "B": r"\kappa = \frac{1}{2} f'(r_{+})", "C": r"k = \frac{1}{2} f'(r_{+})"},
    3: {"A": r"\nabla_{a} \xi_{b} = -\nabla_{b} \xi_{a}", "B": r"\nabla_{a} \xi_{b} = -\nabla_{b} \zeta_{a}",
        "C": r"\nabla_{a} \zeta_{b} = -\nabla_{b} \xi_{a}"},
    4: {"A": r"M = 2 \Omega_{H} J + \frac{\kappa A}{4 \pi}", "B": r"M = 2 \Omega_{H} J + \frac{\kappa A}{4 \pi}",
        "C": r"M = 2 \Omega_{H} J + \frac{\kappa A}{4 \pi}"},
}


def antwort(job):
    if job.kind == "layout":
        return {"bereiche": [{"nr": i, "typ": "formel", "eingerahmt": i == 4} for i in range(1, 60)],
                "fortsetzung_folgeseite": False, "fehlende_bereiche": []}
    if job.kind == "transkription":
        p = job.name.split("transkription-")[1][0]
        return {"zeilen": [{"nr": u, "typ": "formel", "eingerahmt": u == 4,
                            "latex": LESARTEN.get(u, {}).get(p, f"x_{{{u}}} = 0"), "unsicher": False}
                           for u in job.meta["uids"]]}
    if job.kind == "pruefung":
        return {"paare": [{"nr": u, "stimmt": True, "abweichungen": []} for u in job.meta["uids"]]}
    return None


def testfoto(pfad: Path) -> None:
    """Notizseite mit vier Zeilen (für die App-Tests)."""
    import cv2
    import numpy as np
    page = np.full((1400, 1000, 3), 250, np.uint8)
    for x in range(0, 1000, 40):
        cv2.line(page, (x, 0), (x, 1400), (230, 205, 175), 1)
    for y in range(0, 1400, 40):
        cv2.line(page, (0, y), (1000, y), (230, 205, 175), 1)
    zeilen = ["f(r) = 1 - 2M/r", "k = f'(r+)/2", "Va xb = -Vb xa", "M = 2 OH J + kA/4pi"]
    for i, t in enumerate(zeilen):
        cv2.putText(page, t, (90, 230 + i * 230), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.9, (90, 40, 20), 4, cv2.LINE_AA)
    cv2.rectangle(page, (70, 230 + 3 * 230 - 70), (930, 230 + 3 * 230 + 30), (90, 40, 20), 3)
    photo = np.full((1700, 1300, 3), (60, 70, 80), np.uint8)
    photo[150:1550, 150:1150] = page
    cv2.imwrite(str(pfad), photo, [cv2.IMWRITE_JPEG_QUALITY, 92])


def main(argv=None) -> int:
    import uvicorn

    from ..recognize.backend import ReplayBackend
    from .app import app_erstellen
    from .sicherheit import qr_inhalt, zertifikat

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18555)
    ap.add_argument("--home", required=True)
    ap.add_argument("--foto", default=None, help="Testfoto hierhin schreiben")
    a = ap.parse_args(argv)
    home = Path(a.home)
    sdir = home / "server"
    cert, key, fp = zertifikat(sdir)
    app = app_erstellen(home, backend_fabrik=lambda: ReplayBackend(antwort), name="Test-PC")
    code = app.state.n2p.kopplung.neu()
    if a.foto:
        testfoto(Path(a.foto))
    print(qr_inhalt(name="Test-PC", port=a.port, hosts=["127.0.0.1"], fp=fp, code=code), flush=True)
    uvicorn.run(app, host="127.0.0.1", port=a.port, ssl_keyfile=str(key), ssl_certfile=str(cert), log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
