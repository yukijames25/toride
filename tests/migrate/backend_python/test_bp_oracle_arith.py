"""Oracle property tests: arithmetic statements, cobc binary vs. generated Python."""
import os

import pytest

import bp_progs as P
import bp_util as U

SWEEP = int(os.environ.get("TORIDE_SWEEP", "0"))
SEEDS = list(range(1, 4)) + list(range(100, 100 + SWEEP))


@pytest.mark.parametrize("seed", SEEDS)
def test_arithmetic_matches_cobc(seed):
    exe, mod = U.build_pair("arith%d" % seed, source=P.arith_program(seed))
    stdin = P.arith_stdin(seed, 60)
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
