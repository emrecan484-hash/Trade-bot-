#!/bin/bash
# Mac/Linux:  bash gunluk.sh test   |   bash gunluk.sh paper
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)
if [ "$1" = "paper" ]; then BOT_MODE=paper BOT_PROFILE=gunluk "$PY" main.py run
else "$PY" main.py backtest --profile gunluk --days 180 --top 30 2>&1 | tee gunluk_sonuc.txt; fi
