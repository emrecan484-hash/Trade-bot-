#!/bin/bash
# Mac / Linux: bash paper_baslat.sh   (durdurmak için Ctrl + C)
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)
BOT_MODE=paper "$PY" main.py run
