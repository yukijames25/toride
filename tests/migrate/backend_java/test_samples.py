"""End to end: every dev-corpus program reproduces every sample case exactly."""
import os

import pytest

import harness as h

pytestmark = pytest.mark.skipif(not h.HAVE_JAVA, reason="javac/java not installed")


@pytest.mark.parametrize("name", h.dev_programs())
def test_dev_program_samples(name, tmp_path):
    h.translate(os.path.join(h.DEV, name, name + ".cob"), str(tmp_path))
    cases = h.sample_cases(name)
    assert cases
    loaded = [h.load_case(c) for c in cases]
    results = h.run_java_batch(str(tmp_path), [(l[0], l[1]) for l in loaded])
    for case, l, (out, rc, after) in zip(cases, loaded, results):
        assert rc == l[3], "%s: exit code %s, expected %s" % (case, rc, l[3])
        assert out == l[2], "%s: stdout differs" % case
        assert h.changed_files(l[1], after) == l[4], "%s: written files differ" % case


def test_all_twelve_programs_present():
    assert len(h.dev_programs()) == 12
    assert sum(len(h.sample_cases(n)) for n in h.dev_programs()) == 49
