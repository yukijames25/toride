#!/bin/sh
# Rebuild every held-out program with GnuCOBOL (cobc -x) and regenerate the
# expected outputs of every sample from the real binaries.
#
#   ./regen_expected.sh           regenerate expected.stdout / expected.rc /
#                                 expected.files for all samples
#   ./regen_expected.sh --check   rebuild and re-run, compare with what is
#                                 stored, change nothing; exit 1 on mismatch
#
# Each sample runs in a fresh temporary directory that holds only the files
# from <sample>/files/.  Binaries are built in a temporary directory and are
# never left in the repository.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
MODE=${1:-regen}
TMP=$(mktemp -d "${TMPDIR:-/tmp}/heldout.XXXXXX") || exit 2
trap 'rm -rf "$TMP"' EXIT INT TERM
FAIL=0
NSAMPLES=0

for COB in "$HERE"/*/*.cob; do
    DIR=$(dirname "$COB")
    NAME=$(basename "$COB" .cob)
    mkdir -p "$TMP/bin"
    if ! (cd "$TMP/bin" && cobc -x -o "$NAME" "$COB") 2>"$TMP/cobc.log"; then
        echo "COMPILE FAILED: $NAME"; cat "$TMP/cobc.log"; FAIL=1; continue
    fi
    for S in "$DIR"/sample "$DIR"/samples_extra/*; do
        [ -f "$S/stdin.txt" ] || continue
        NSAMPLES=$((NSAMPLES + 1))
        WORK="$TMP/work"; OUT="$TMP/out"
        rm -rf "$WORK" "$OUT"; mkdir -p "$WORK" "$OUT/files"
        if [ -d "$S/files" ]; then cp "$S"/files/* "$WORK"/ 2>/dev/null; fi
        (cd "$WORK" && timeout 20 "$TMP/bin/$NAME" <"$S/stdin.txt" \
            >"$OUT/stdout" 2>"$OUT/stderr"; echo $? >"$OUT/rc")
        # output files = anything in the work directory that was not an input
        for F in "$WORK"/*; do
            [ -f "$F" ] || continue
            B=$(basename "$F")
            [ -f "$S/files/$B" ] && cmp -s "$F" "$S/files/$B" && continue
            cp "$F" "$OUT/files/$B"
        done
        if [ "$MODE" = "--check" ]; then
            OK=1
            cmp -s "$OUT/stdout" "$S/expected.stdout" || OK=0
            cmp -s "$OUT/rc" "$S/expected.rc" || OK=0
            if [ -d "$S/expected.files" ]; then
                diff -r "$OUT/files" "$S/expected.files" >/dev/null || OK=0
            else
                [ -z "$(ls -A "$OUT/files")" ] || OK=0
            fi
            if [ $OK -eq 0 ]; then echo "MISMATCH: ${S#$HERE/}"; FAIL=1; fi
        else
            cp "$OUT/stdout" "$S/expected.stdout"
            cp "$OUT/rc" "$S/expected.rc"
            rm -rf "$S/expected.files"
            if [ -n "$(ls -A "$OUT/files")" ]; then
                mkdir "$S/expected.files"
                cp "$OUT"/files/* "$S/expected.files"/
            fi
        fi
    done
done
echo "$NSAMPLES samples processed, mode=$MODE, fail=$FAIL"
exit $FAIL
