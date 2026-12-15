#!/usr/bin/env bash
# Notiz2Paper am PC einrichten (Linux/macOS). Aufruf im Ordner "server":  bash einrichten.sh
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null; then
  echo "Python 3 fehlt. Ubuntu/Debian: sudo apt install python3 python3-venv"; exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "Lege die Python-Umgebung .venv an …"
  if ! python3 -m venv .venv; then
    rm -rf .venv
    echo "Das Modul 'venv' fehlt. Ubuntu/Debian: sudo apt install python3-venv   – danach nochmal: bash einrichten.sh"
    exit 1
  fi
fi
echo "Installiere Notiz2Paper und die Python-Pakete (beim ersten Mal einige Minuten) …"
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -e .
echo
.venv/bin/n2p doctor || true
echo
echo "Fertig. Server starten mit:  bash start.sh"
