#!/bin/sh
# Run every measurement of eval/PROTOCOL.md for one data set, with the
# pre-registered budgets and seed, then render eval/results/SUMMARY.md.
#
#   sh eval/scripts/run_all.sh dev
#   sh eval/scripts/run_all.sh heldout     # ONLY after the translator is frozen (tag freeze-v1)
#
# Environment: JOBS (default 3), SKIP_PUBLIC=1 (skip the GnuCOBOL corpus),
#              SEEDS (metric 2 input seeds, default "20261201"; SEEDS=20261201,1,2 adds the optional 3-seed spread, about 3x the time)
set -u
SET="${1:?usage: run_all.sh dev|heldout}"
case "$SET" in dev|heldout) ;; *) echo "set must be dev or heldout" >&2; exit 2 ;; esac
JOBS="${JOBS:-3}"
SEEDS="${SEEDS:-20261201}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 2
S=eval/scripts
R=eval/results
mkdir -p "$R/logs"
FAILED=""

step() {  # step <log name> <command...>
    name="$1"; shift
    echo "== $name: $*"
    if "$@" >"$R/logs/$name.log" 2>&1; then
        tail -n 1 "$R/logs/$name.log"
    else
        echo "   FAILED (see $R/logs/$name.log)"; tail -n 3 "$R/logs/$name.log"
        FAILED="$FAILED $name"
    fi
}

# metric 1: toride-rule Python first (it builds and caches the suites every other arm reuses)
for pair in "toride-rule python" "toride-rule java" "baseline python" "baseline java"; do
    set -- $pair
    step "m1-$SET-$1-$2" python $S/metric1_equivalence.py --set "$SET" --arm "$1" --lang "$2" \
        --jobs "$JOBS" --out "$R/m1-$SET-$1-$2.json"
done

# metric 3: SAST diff, every arm and language (reuses the metric-1 work dir for toride-rule)
for pair in "toride-rule python" "toride-rule java" "baseline python" "baseline java"; do
    set -- $pair
    step "m3-$SET-$1-$2" python $S/metric3_sast.py --set "$SET" --arm "$1" --lang "$2" \
        --jobs "$JOBS" --out "$R/m3-$SET-$1-$2.json"
done

# third-party corpus (independent of the set)
if [ "${SKIP_PUBLIC:-0}" != "1" ]; then
    for lang in python java; do
        step "public-$lang" python $S/metric1_public.py --lang "$lang" --jobs "$JOBS" \
            --out "$R/public-$lang.json"
    done
fi

# metric 2 (the slow one, so last): mutants of the verified toride-rule Python programs
step "m2-$SET" python $S/metric2_mutation.py --set "$SET" --in "$R/m1-$SET-toride-rule-python.json" \
    --seeds "$SEEDS" --jobs "$JOBS" --out "$R/m2-$SET.json"

step "summarize" python $S/summarize.py "$R"/*.json
if [ -n "$FAILED" ]; then
    echo "FAILED steps:$FAILED" >&2
    exit 1
fi
echo "all steps done; see $R/SUMMARY.md"
