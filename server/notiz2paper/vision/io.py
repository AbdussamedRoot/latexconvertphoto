"""Bilder laden (EXIF-Drehung angewendet)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def load_image(path: str | Path) -> np.ndarray:
    """Lädt jpg/png/webp als BGR uint8; die EXIF-Orientierung wird angewendet.

    PIL statt ``cv2.imread``: funktioniert auch mit Nicht-ASCII-Pfaden unter Windows.
    """
    p = Path(path)
    with Image.open(p) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            arr = np.asarray(im, dtype=np.float32)
            mx = float(arr.max()) or 1.0
            arr = (arr * (255.0 / (65535.0 if mx > 255 else 255.0))).clip(0, 255).astype(np.uint8)
            return np.ascontiguousarray(np.repeat(arr[..., None], 3, axis=2))
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, im)
        im = im.convert("RGB")
        rgb = np.asarray(im, dtype=np.uint8)
    return np.ascontiguousarray(rgb[..., ::-1])
