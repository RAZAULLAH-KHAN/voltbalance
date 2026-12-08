#!/usr/bin/env bash
# Official experiment pipeline (docs 04 §6.1). Run from the repo root with the web server STOPPED.
#   E1  scheduler comparison: serial reference grid + 4-worker grid (verified against it)
#   E3  ablation study (50 runs)
#   E5  HiGHS thread study (single process, separate from the speedup test)
#   E2  speedup benchmark: 1, 2, 4, 8 workers × 3 reps, dynamic queue, given order
#   E4  static blocks and longest-first, p = 1, 4, 8 × 2 reps
set -euo pipefail
export PYTHONUTF8=1
CFG=config/presets/deterministic.yaml
stamp() { echo "=== $(date '+%Y-%m-%d %H:%M:%S') $*"; }

stamp "E1a serial reference grid";    vb grid --workers 1 --backend serial --config $CFG
stamp "E1b 4-worker grid";            vb grid --workers 4 --mode dynamic --config $CFG
stamp "E3 ablation";                  vb ablation --workers 6 --config $CFG
stamp "E5 HiGHS threads";             vb highs-threads --threads 1 2 4 8 --condition reduced --seed 4 --config $CFG
stamp "E2 benchmark dynamic/given";   vb benchmark --workers 1 2 4 8 --reps 3 --mode dynamic --order given --config $CFG --note "E2 main"
stamp "E4a benchmark static";         vb benchmark --workers 1 4 8 --reps 2 --mode static --order given --config $CFG --note "E4 static" --no-warmup
stamp "E4b benchmark longest-first";  vb benchmark --workers 1 4 8 --reps 2 --mode dynamic --order longest_first --config $CFG --note "E4 longest-first" --no-warmup
stamp "ALL DONE"
