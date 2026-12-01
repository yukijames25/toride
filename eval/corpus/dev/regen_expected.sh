#!/bin/bash
# Rebuild every dev-corpus program with GnuCOBOL and regenerate (default)
# or verify (--check) the expected outputs of every sample.
#
#   ./regen_expected.sh           regenerate expected.* from the real binaries
#   ./regen_expected.sh --check   compare only; exit 1 on any difference
#
# Each case directory (sample/ and samples_extra/<n>/) holds stdin.txt and,
# optionally, files/ (input files copied into the working directory).
# The binary runs in a fresh temporary directory; whatever files it creates
# or changes there are stored under expected.files/.
# Binaries and work directories live in a temp dir and are removed on exit.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
MODE="regen"
[ "${1:-}" = "--check" ] && MODE="check"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail=0
cases=0

for src in "$HERE"/*/*.cob; do
    name="$(basename "$src" .cob)"
    dir="$(dirname "$src")"
    mkdir -p "$TMP/bin"
    if ! (cd "$TMP/bin" && cobc -x -o "$name" "$src" 2>"$TMP/cobc.log"); then
        echo "BUILD FAILED: $name"; cat "$TMP/cobc.log"; fail=1; continue
    fi
    for c in "$dir"/sample "$dir"/samples_extra/*; do
        [ -f "$c/stdin.txt" ] || continue
        cases=$((cases + 1))
        work="$TMP/work"; got="$TMP/got"
        rm -rf "$work" "$got"; mkdir -p "$work" "$got/expected.files"
        if [ -d "$c/files" ]; then cp "$c"/files/* "$work"/ 2>/dev/null; fi
        (cd "$work" && timeout 20 "$TMP/bin/$name" <"$c/stdin.txt" \
            >"$got/expected.stdout" 2>"$got/stderr")
        echo "$?" >"$got/expected.rc"
        if [ -s "$got/stderr" ]; then
            echo "NOTE: stderr output in ${c#$HERE/}:"; cat "$got/stderr"
        fi
        # output files = new or modified files in the working directory
        for f in "$work"/*; do
            [ -f "$f" ] || continue
            b="$(basename "$f")"
            if [ ! -f "$c/files/$b" ] || ! cmp -s "$f" "$c/files/$b"; then
                cp "$f" "$got/expected.files/$b"
            fi
        done
        rmdir "$got/expected.files" 2>/dev/null
        if [ "$MODE" = "regen" ]; then
            rm -rf "$c/expected.files"
            cp "$got/expected.stdout" "$got/expected.rc" "$c"/
            [ -d "$got/expected.files" ] && cp -r "$got/expected.files" "$c"/
        else
            ok=1
            cmp -s "$got/expected.stdout" "$c/expected.stdout" || ok=0
            cmp -s "$got/expected.rc" "$c/expected.rc" || ok=0
            if [ -d "$got/expected.files" ] || [ -d "$c/expected.files" ]; then
                diff -r "$got/expected.files" "$c/expected.files" \
                    >/dev/null 2>&1 || ok=0
            fi
            if [ "$ok" = 0 ]; then
                echo "MISMATCH: ${c#$HERE/}"; fail=1
            fi
        fi
    done
done
echo "$MODE: $cases cases, fail=$fail"
exit $fail
