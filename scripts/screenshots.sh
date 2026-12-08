#!/usr/bin/env bash
# Capture website screenshots with headless Chrome (server must be running on :8000).
# Usage: bash scripts/screenshots.sh <run_id_url_encoded>
set -u
CHROME="/c/Program Files/Google/Chrome/Application/chrome.exe"
OUT="$(cd "$(dirname "$0")/.." && pwd -W 2>/dev/null || pwd)/reports/screenshots"
mkdir -p "$OUT"
RUN="${1:-}"
shot() {  # name path height
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 \
    --window-size=1440,"$3" --virtual-time-budget=9000 --run-all-compositor-stages-before-draw \
    --screenshot="$OUT/$1.png" "http://127.0.0.1:${PORT:-8077}$2" >/dev/null 2>&1
  echo "$1 -> $OUT/$1.png"
}
shot overview / 1500
shot scenario /scenario 2300
shot compare /compare 2900
shot parallel /parallel 2900
shot ablation /ablation 1500
shot history /history 1100
shot about /about 2600
[ -n "$RUN" ] && shot run_detail "/runs/$RUN" 2700
