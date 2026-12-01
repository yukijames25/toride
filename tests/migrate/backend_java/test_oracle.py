"""Oracle property tests: generated probe programs, cobc binary vs translated Java.

Default: 250 seeded cases per topic. TORIDE_ORACLE_N / TORIDE_ORACLE_SEEDS widen the sweep.
"""
import os
import random

import pytest

import harness as h
import oracle_gen as g

pytestmark = pytest.mark.skipif(not (h.HAVE_JAVA and h.HAVE_COBC), reason="cobc/javac not installed")

N = int(os.environ.get("TORIDE_ORACLE_N", "250"))
SEEDS = int(os.environ.get("TORIDE_ORACLE_SEEDS", "1"))


def _compare(cob, tmp):
    exe = h.build_cobol(cob, tmp)
    jd = os.path.join(tmp, "java")
    h.translate(cob, jd)
    out, rc, _ = h.run_cobol(exe, b"", {})
    jout, jrc, _ = h.run_java_batch(jd, [(b"", {})])[0]
    return out, rc, jout, jrc


@pytest.mark.parametrize("kind", ["arith", "move", "cmp", "string"])
@pytest.mark.parametrize("seed", range(SEEDS))
def test_oracle(kind, seed, tmp_path):
    rng = random.Random("oracle-%s-%d" % (kind, seed))
    cases = getattr(g, kind + "_cases")(rng, N)
    cob, kept = g.build_cases("P" + kind.upper(), cases, str(tmp_path))
    assert len(kept) > N * 0.6
    out, rc, jout, jrc = _compare(cob, str(tmp_path))
    a, b = out.split(b"#"), jout.split(b"#")
    bad = []
    for x, y in zip(a, b):
        if x != y:
            idx = int(x.split(b"\n")[0])
            bad.append((kept[idx], x, y))
    assert not bad, "%d of %d cases differ; first: %r" % (len(bad), len(kept), bad[0])
    assert len(a) == len(b)
    assert str(rc) == jrc


def test_control_flow_and_storage(tmp_path):
    out, rc, jout, jrc = _compare(os.path.join(h.HERE, "misc_probe.cob"), str(tmp_path))
    assert jout == out
    assert jrc == str(rc) == "7"
