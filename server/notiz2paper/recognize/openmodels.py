"""Offene, lokal laufende Formel-Erkenner als mögliche Zweitmeinung (optional).

Die Bilder werden ausschließlich lokal verarbeitet; Netz nur beim einmaligen Herunterladen
der Gewichte. Ob eine Zweitmeinung die Erkennung verbessert, wird gemessen
(siehe ``docs/messungen``) – sie ist standardmäßig ausgeschaltet.

Unterstützt: **Pix2Text-MFR 1.5** (breezedeus/pix2text-mfr-1.5, MIT-Lizenz, TrOCR-Architektur,
ONNX). Benötigt nur ``onnxruntime`` und ``tokenizers`` (``pip install -e .[zweitmeinung]``),
kein PyTorch.
"""
from __future__ import annotations

import os
import urllib.request
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

P2T_REPO = "breezedeus/pix2text-mfr-1.5"
P2T_REVISION = "1cef9f0bdcd6a4c63df7de1311fb0894593340cc"     # fest, damit Messungen reproduzierbar sind
P2T_FILES = ("encoder_model.onnx", "decoder_model.onnx", "tokenizer.json", "generation_config.json",
             "config.json")


def models_dir() -> Path:
    home = os.environ.get("N2P_HOME")
    return (Path(home) if home else Path.home() / "Notiz2Paper") / "modelle"


class OpenModel:
    name = "basis"

    def available(self) -> bool:
        raise NotImplementedError

    def load(self) -> None:
        raise NotImplementedError

    def recognize(self, images: list[np.ndarray]) -> list[str]:
        raise NotImplementedError


class Pix2TextMFR(OpenModel):
    """Pix2Text-MFR 1.5 über onnxruntime (gieriges Dekodieren, ohne Cache – Formeln sind kurz)."""

    name = "pix2text-mfr-1.5"
    SIZE = 384
    BOS, EOS = 1, 2
    MAX_TOKENS = 256

    def __init__(self, model_dir: Optional[Path] = None, threads: int = 0):
        self.dir = Path(model_dir) if model_dir else models_dir() / self.name
        self.threads = threads
        self._enc = self._dec = self._tok = None

    def available(self) -> bool:
        return all((self.dir / f).exists() for f in P2T_FILES[:3]) and _deps_ok()

    def download(self, log=print) -> None:
        """Lädt die Gewichte (einmalig, ca. 120 MB) von huggingface.co herunter."""
        self.dir.mkdir(parents=True, exist_ok=True)
        for f in P2T_FILES:
            dst = self.dir / f
            if dst.exists() and dst.stat().st_size > 0:
                continue
            url = f"https://huggingface.co/{P2T_REPO}/resolve/{P2T_REVISION}/{f}"
            log(f"Lade {f} …")
            tmp = dst.with_suffix(dst.suffix + ".part")
            with urllib.request.urlopen(url, timeout=600) as r, open(tmp, "wb") as out:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            tmp.rename(dst)

    def load(self) -> None:
        if self._enc is not None:
            return
        if not _deps_ok():
            raise RuntimeError("Für die Zweitmeinung fehlen Pakete: pip install onnxruntime tokenizers")
        if not all((self.dir / f).exists() for f in P2T_FILES[:3]):
            raise RuntimeError(f"Modell nicht gefunden in {self.dir} – zuerst herunterladen "
                               "(n2p zweitmeinung --laden).")
        import onnxruntime as ort
        from tokenizers import Tokenizer
        so = ort.SessionOptions()
        if self.threads:
            so.intra_op_num_threads = self.threads
        so.log_severity_level = 3
        prov = ["CPUExecutionProvider"]
        self._enc = ort.InferenceSession(str(self.dir / "encoder_model.onnx"), so, providers=prov)
        self._dec = ort.InferenceSession(str(self.dir / "decoder_model.onnx"), so, providers=prov)
        self._tok = Tokenizer.from_file(str(self.dir / "tokenizer.json"))

    @classmethod
    def preprocess(cls, img: np.ndarray) -> np.ndarray:
        """Wie TrOCR/DeiT: RGB, 384×384 bikubisch, (x/255 − 0,5)/0,5, Kanäle zuerst."""
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
        else:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        img = cv2.resize(img, (cls.SIZE, cls.SIZE), interpolation=cv2.INTER_CUBIC)
        x = (img.astype(np.float32) / 255.0 - 0.5) / 0.5
        return x.transpose(2, 0, 1)

    def recognize(self, images: list[np.ndarray]) -> list[str]:
        self.load()
        out: list[str] = []
        for img in images:
            try:
                out.append(self._one(img))
            except Exception:       # ein kaputtes Bild darf die anderen nicht verhindern
                out.append("")
        return out

    def _one(self, img: np.ndarray) -> str:
        assert self._enc is not None and self._dec is not None and self._tok is not None
        pix = self.preprocess(img)[None]
        hidden = self._enc.run(None, {"pixel_values": pix})[0]
        ids = [self.BOS]
        for _ in range(self.MAX_TOKENS):
            logits = self._dec.run(None, {"input_ids": np.array([ids], np.int64),
                                          "encoder_hidden_states": hidden})[0]
            nxt = int(np.argmax(logits[0, -1]))
            if nxt == self.EOS:
                break
            ids.append(nxt)
        return self._tok.decode(ids[1:], skip_special_tokens=True).strip()


def _deps_ok() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
        return True
    except ImportError:
        return False


_MODELS = {Pix2TextMFR.name: Pix2TextMFR}


def available_models() -> list[str]:
    """Installierte und nutzbare Modelle (ohne sie zu laden)."""
    return [n for n, cls in _MODELS.items() if cls().available()]


def get_model(name: str = Pix2TextMFR.name, **kw) -> OpenModel:
    if name not in _MODELS:
        raise KeyError(f"Unbekanntes Modell {name!r} (verfügbar: {', '.join(_MODELS)})")
    return _MODELS[name](**kw)
