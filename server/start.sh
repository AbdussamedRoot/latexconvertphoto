#!/usr/bin/env bash
# Startet den Notiz2Paper-Server (vorher einmal: bash einrichten.sh). Weitere Optionen: bash start.sh --koppeln
cd "$(dirname "$0")"
if [ ! -x .venv/bin/n2p ]; then
  echo "Noch nicht eingerichtet – bitte zuerst:  bash einrichten.sh"; exit 1
fi
exec .venv/bin/n2p server "$@"
