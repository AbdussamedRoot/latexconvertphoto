"""Sichere Verbindung zwischen App und PC.

* **TLS mit eigenem Zertifikat.** Der PC erzeugt beim ersten Start ein Zertifikat. Die App
  bekommt dessen Fingerabdruck (SHA-256) über den QR-Code und vertraut danach nur genau diesem
  Zertifikat („Pinning“). Eine Zertifizierungsstelle braucht es nicht, und im WLAN kann sich
  niemand unbemerkt dazwischenschalten.
* **Kopplung per QR-Code.** Der QR-Code enthält einen Einmal-Code. Er ist 10 Minuten gültig und
  nach 5 Fehlversuchen gesperrt. Die App tauscht ihn gegen ein Geräte-Token. Auf dem PC wird
  nur der SHA-256-Hash des Tokens gespeichert.
* Jede Anfrage außer ``/api/hallo`` und ``/api/koppeln`` braucht dieses Token.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # ohne 0/O, 1/I
CODE_GUELTIG_S = 600
MAX_FEHLVERSUCHE = 5


def _schreiben(pfad: Path, text: str, privat: bool = False) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(pfad.suffix + ".tmp")
    tmp.write_text(text, "utf-8")
    if privat and os.name == "posix":
        os.chmod(tmp, 0o600)
    os.replace(tmp, pfad)


# --------------------------------------------------------------------------- Zertifikat

def fingerabdruck(cert_pem: bytes) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    der = x509.load_pem_x509_certificate(cert_pem).public_bytes(serialization.Encoding.DER)
    return hashlib.sha256(der).hexdigest()


def zertifikat(ordner: Path) -> tuple[Path, Path, str]:
    """Gibt (cert.pem, key.pem, Fingerabdruck) zurück; erzeugt beides beim ersten Aufruf."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    ordner = Path(ordner)
    cert_p, key_p = ordner / "zertifikat.pem", ordner / "schluessel.pem"
    if cert_p.is_file() and key_p.is_file():
        try:
            return cert_p, key_p, fingerabdruck(cert_p.read_bytes())
        except ValueError:
            pass                                     # kaputt -> neu erzeugen
    key = ec.generate_private_key(ec.SECP256R1())
    host = socket.gethostname() or "pc"
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Notiz2Paper {host}"[:64])])
    san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    try:
        san.append(x509.DNSName(host.encode("idna").decode("ascii")))
    except UnicodeError:
        pass
    jetzt = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(jetzt - dt.timedelta(days=1)).not_valid_after(jetzt + dt.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    _schreiben(key_p, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()).decode("ascii"), privat=True)
    pem = cert.public_bytes(serialization.Encoding.PEM)
    _schreiben(cert_p, pem.decode("ascii"))
    return cert_p, key_p, fingerabdruck(pem)


# --------------------------------------------------------------------------- Adressen

def _tailscale_exe() -> Optional[str]:
    exe = shutil.which("tailscale")
    if exe:
        return exe
    for p in (r"C:\Program Files\Tailscale\tailscale.exe",
              "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        if os.path.isfile(p):
            return p
    return None


def tailscale_adressen() -> list[str]:
    """IPv4-Adresse und MagicDNS-Name dieses PCs im Tailscale-Netz (leer, wenn nicht installiert)."""
    exe = _tailscale_exe()
    if not exe:
        return []
    out: list[str] = []
    try:
        r = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=8)
        st = json.loads(r.stdout or "{}")
        selbst = st.get("Self") or {}
        out += [ip for ip in selbst.get("TailscaleIPs") or [] if ":" not in ip]
        dns = (selbst.get("DNSName") or "").rstrip(".")
        if dns:
            out.append(dns)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return out


def _art(adr: str) -> int:
    try:
        ip = ipaddress.ip_address(adr)
    except ValueError:
        return 2                                      # Hostname (z. B. MagicDNS)
    if ip in ipaddress.ip_network("100.64.0.0/10"):
        return 1                                      # Tailscale
    return 0 if ip.is_private else 3


def lokale_adressen(*, mit_tailscale: bool = True) -> list[str]:
    """IPv4-Adressen, unter denen das Handy den PC erreichen kann: WLAN/LAN zuerst, dann Tailscale."""
    gefunden: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 9))              # sendet nichts; zeigt nur die Standard-Schnittstelle
            gefunden.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            gefunden.append(info[4][0])
    except OSError:
        pass
    if mit_tailscale:
        gefunden += tailscale_adressen()
    out: list[str] = []
    for a in gefunden:
        if a in out or a.startswith("127.") or a.startswith("169.254.") or a == "0.0.0.0":
            continue
        out.append(a)
    return sorted(out, key=_art)


# --------------------------------------------------------------------------- Geräte und Kopplung

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Geraete:
    """Gekoppelte Geräte (``geraete.json``); gespeichert wird nur der Hash des Tokens."""

    def __init__(self, ordner: Path) -> None:
        self.datei = Path(ordner) / "geraete.json"
        self._lock = threading.Lock()

    def _laden(self) -> list[dict]:
        try:
            return json.loads(self.datei.read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def liste(self) -> list[dict]:
        return [{k: v for k, v in g.items() if k != "hash"} for g in self._laden()]

    def neu(self, name: str) -> tuple[str, str]:
        token = secrets.token_urlsafe(32)
        with self._lock:
            gs = self._laden()
            gid = secrets.token_hex(4)
            gs.append({"id": gid, "name": (name or "Handy")[:60], "hash": _hash(token),
                       "erstellt": time.time(), "zuletzt": time.time()})
            _schreiben(self.datei, json.dumps(gs, ensure_ascii=False, indent=1), privat=True)
        return gid, token

    def pruefen(self, token: str) -> Optional[dict]:
        if not token:
            return None
        h = _hash(token)
        with self._lock:
            gs = self._laden()
            treffer = None
            for g in gs:
                if hmac.compare_digest(g.get("hash", ""), h):
                    treffer = g
            if treffer is None:
                return None
            if time.time() - treffer.get("zuletzt", 0) > 300:
                treffer["zuletzt"] = time.time()
                _schreiben(self.datei, json.dumps(gs, ensure_ascii=False, indent=1), privat=True)
            return {k: v for k, v in treffer.items() if k != "hash"}

    def entfernen(self, gid: str) -> bool:
        with self._lock:
            gs = self._laden()
            rest = [g for g in gs if g.get("id") != gid]
            if len(rest) == len(gs):
                return False
            _schreiben(self.datei, json.dumps(rest, ensure_ascii=False, indent=1), privat=True)
            return True


class Kopplung:
    """Einmal-Code für die Kopplung (``kopplung.json``, damit auch ``n2p koppeln`` aus einem
    zweiten Fenster einen neuen Code für den laufenden Server erzeugen kann)."""

    def __init__(self, ordner: Path) -> None:
        self.datei = Path(ordner) / "kopplung.json"
        self._lock = threading.Lock()

    def neu(self, gueltig_s: int = CODE_GUELTIG_S) -> str:
        roh = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        code = f"{roh[:4]}-{roh[4:]}"
        with self._lock:
            _schreiben(self.datei, json.dumps({"hash": _hash(code), "ablauf": time.time() + gueltig_s,
                                               "fehlversuche": 0}), privat=True)
        return code

    @staticmethod
    def normieren(code: str) -> str:
        c = "".join(ch for ch in (code or "").upper() if ch.isalnum())
        return f"{c[:4]}-{c[4:]}" if len(c) == 8 else c

    def einloesen(self, code: str) -> tuple[bool, str]:
        """(ok, Meldung). Der Code ist danach verbraucht; nach 5 Fehlversuchen gesperrt."""
        with self._lock:
            try:
                st = json.loads(self.datei.read_text("utf-8"))
            except (OSError, ValueError):
                return False, "Am PC ist gerade kein Kopplungs-Code aktiv. Starte dort `n2p koppeln`."
            if time.time() > st.get("ablauf", 0):
                self.datei.unlink(missing_ok=True)
                return False, "Der Kopplungs-Code ist abgelaufen. Starte am PC `n2p koppeln` für einen neuen."
            if hmac.compare_digest(st.get("hash", ""), _hash(self.normieren(code))):
                self.datei.unlink(missing_ok=True)
                return True, "Gekoppelt."
            st["fehlversuche"] = st.get("fehlversuche", 0) + 1
            if st["fehlversuche"] >= MAX_FEHLVERSUCHE:
                self.datei.unlink(missing_ok=True)
                return False, "Zu viele falsche Versuche – der Code ist gesperrt. Starte am PC `n2p koppeln`."
            _schreiben(self.datei, json.dumps(st), privat=True)
            return False, "Falscher Kopplungs-Code."


def qr_inhalt(*, name: str, port: int, hosts: list[str], fp: str, code: str) -> str:
    """Kompakter JSON-Text für den QR-Code (die App liest genau dieses Format)."""
    return json.dumps({"n2p": 1, "name": name, "port": port, "hosts": hosts, "fp": fp, "code": code},
                      ensure_ascii=False, separators=(",", ":"))


def qr_ausgeben(text: str, png: Optional[Path] = None) -> None:
    """QR-Code im Terminal anzeigen und optional als PNG speichern."""
    import qrcode
    qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(text)
    qr.make(fit=True)
    try:
        qr.print_ascii(invert=True)
    except UnicodeEncodeError:                         # sehr alte Windows-Konsole
        print("(Der QR-Code lässt sich in diesem Fenster nicht anzeigen – öffne die PNG-Datei.)")
    if png is not None:
        png.parent.mkdir(parents=True, exist_ok=True)
        qr.make_image(fill_color="black", back_color="white").save(str(png))
