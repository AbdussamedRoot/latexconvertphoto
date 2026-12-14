"""Bildvorbereitung für Notiz2Paper: Blatt finden/entzerren/ausrichten, Beleuchtung,
Raster entfernen, Tinte, Qualität, Zeilen-Regionen, Ausschnitte, Nahaufnahmen."""
from .io import load_image
from .prepare import prepare_page
from .quality import assess_quality

__all__ = ["load_image", "prepare_page", "assess_quality", "segment_regions", "crop_region", "tile_crop",
           "draw_marks", "register_closeup", "best_source_crop"]


def __getattr__(name):  # vorübergehend, bis alle Module da sind
    raise AttributeError(name)
