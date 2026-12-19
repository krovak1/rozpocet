#!/usr/bin/env bash
# Sestavi dist/Rozpocet a rovnou z nej udela deb + rpm do release/.
# Pouziti: bash build_linux.sh [verze] [pre]   (viz package_linux.sh)
set -e
cd "$(dirname "$0")"
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pyinstaller --noconfirm --onefile --windowed --name Rozpocet --hidden-import PyQt6.QtSvg --add-data "fonts:fonts" rozpocet.py
deactivate
bash package_linux.sh "$@"
