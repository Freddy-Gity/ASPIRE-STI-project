#!/bin/sh
# Lancement sous macOS / Linux : sh lancer.sh
cd "$(dirname "$0")" && exec python3 aspire.py "$@"
