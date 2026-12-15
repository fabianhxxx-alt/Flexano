#!/usr/bin/env bash
# Alter Start-Befehl – macht jetzt dasselbe wie „flexano start“.
#   ./start.sh            starten        ./start.sh doktor    prüfen & reparieren
#   ./start.sh chat       im Terminal    ./start.sh setup     einrichten
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || exec ./install.sh
exec .venv/bin/python -m flexano "${@:-start}"
