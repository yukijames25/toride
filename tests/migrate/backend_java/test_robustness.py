"""Garbage in, same garbage out: seeded damaged stdin / input files, original vs translation.

TORIDE_FUZZ_N sets the number of cases per program (default 200).
"""
import os

import pytest

import fuzzing
import harness as h

pytestmark = pytest.mark.skipif(not (h.HAVE_JAVA and h.HAVE_COBC), reason="cobc/javac not installed")

N = int(os.environ.get("TORIDE_FUZZ_N", "200"))


@pytest.mark.parametrize("name", h.dev_programs())
def test_garbage_inputs_agree(name, tmp_path):
    cob = os.path.join(h.DEV, name, name + ".cob")
    h.translate(cob, str(tmp_path))
    exe = h.build_cobol(cob, str(tmp_path))
    samples = [h.load_case(c)[:2] for c in h.sample_cases(name)]
    cases = fuzzing.cases_for(name, samples, N)
    results = h.run_java_batch(str(tmp_path), cases)
    bad = []
    for i, ((stdin, files), (jout, jrc, jfiles)) in enumerate(zip(cases, results)):
        out, rc, after = h.run_cobol(exe, stdin, files)
        if out != jout or str(rc) != jrc or after != jfiles:
            bad.append((i, rc, jrc))
    assert not bad, "%s: %d of %d garbage cases disagree, first (case, cobc rc, java rc): %r" % (
        name, len(bad), N, bad[0])
