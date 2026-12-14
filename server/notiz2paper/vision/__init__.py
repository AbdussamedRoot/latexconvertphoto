"""Bildvorbereitung für Notiz2Paper.

Öffentliche API (siehe Docstrings der Funktionen):

* ``load_image(path)`` – BGR uint8, EXIF-Drehung angewendet
* ``prepare_page(img_or_path, *, detect_page=True, max_side=4000)`` – Blatt finden, entzerren,
  ausrichten; ``enhanced``/``clean``/``ink``, Papierinfo, Qualität
* ``assess_quality(img_bgr, *, page_mask=None, px_per_mm=None)``
* ``segment_regions(page)`` – Zeilen-Regionen in Lesereihenfolge
* ``crop_region(page, bbox, variant, ...)`` – 'tight' | 'context' | 'binar' | 'original'
* ``tile_crop(img, *, max_width=2400, overlap=0.15)``
* ``draw_marks(page, regions, *, max_long_edge=2400)`` – (bild, skalierung)
* ``register_closeup(page, closeup_bgr)`` – Homographie Nahaufnahme -> rectified oder None
* ``best_source_crop(page, closeups, bbox, variant, **kw)``
"""
from .crops import crop_region, draw_marks, tile_crop
from .io import load_image
from .prepare import prepare_page
from .quality import assess_quality
from .register import best_source_crop, register_closeup
from .segment import segment_regions

__all__ = ["load_image", "prepare_page", "assess_quality", "segment_regions", "crop_region", "tile_crop",
           "draw_marks", "register_closeup", "best_source_crop"]
