"""Oracle property tests: MOVE between all category pairs and numeric editing/de-editing."""
import os

import bp_progs as P
import bp_util as U

SWEEP = int(os.environ.get("TORIDE_SWEEP", "0"))


def _same(exe, mod, stdin):
    exp = U.run_cobol(exe, stdin)
    got = U.run_python(mod, stdin)
    if exp != got:
        a = exp[0].split(b"\n")
        b = got[0].split(b"\n")
        for i in range(max(len(a), len(b))):
            x = a[i] if i < len(a) else None
            y = b[i] if i < len(b) else None
            assert x == y, "first difference at output line %d (cobc first)" % i
    assert exp == got


def test_move_matrix_matches_cobc():
    exe, mod = U.build_pair("movemx", source=P.move_program())
    _same(exe, mod, P.move_stdin(1, 60 + 40 * SWEEP))


def test_edited_pictures_match_cobc():
    exe, mod = U.build_pair("editmx", source=P.edit_program())
    _same(exe, mod, P.edit_stdin(1, 40 + 40 * SWEEP))
