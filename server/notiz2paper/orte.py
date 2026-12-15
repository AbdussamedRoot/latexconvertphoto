"""Wo Notiz2Paper auf dem PC seine Daten ablegt (Standard: ~/Notiz2Paper, änderbar mit N2P_HOME)."""
from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    env = os.environ.get("N2P_HOME")
    return Path(env) if env else Path.home() / "Notiz2Paper"
