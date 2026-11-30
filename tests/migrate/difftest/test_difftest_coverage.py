import struct

import pytest

from conftest import needs_cobc, needs_gcov, program
from toride.migrate.difftest.coverage import CobolCoverageProbe, bucket, parse_gcda
from toride.migrate.difftest.generators import generate
from toride.migrate.difftest.inputspec import extract_input_spec
from toride.migrate.difftest.testcase import TestCase

EMPTY = TestCase(id="empty")
ADD = TestCase(id="add", stdin=b"ADD00200010000125\nEND\n")
SUB = TestCase(id="sub", stdin=b"SUB00200010000125\nEND\n")


def test_parse_gcda_layout():
    def rec(tag, payload):
        return struct.pack("<Ii", tag, len(payload)) + payload

    data = struct.pack("<4I", 0x67636461, 0x4233332A, 1, 2)
    data += rec(0xA1000000, struct.pack("<2I", 1, 2))                 # object summary
    data += rec(0x01000000, struct.pack("<3I", 7, 8, 9))              # function
    data += rec(0x01A10000, struct.pack("<3q", 5, 0, 1))              # 3 arc counters
    data += rec(0x01000000, struct.pack("<3I", 1, 2, 3))
    data += struct.pack("<Ii", 0x01A10000, -16)                       # 2 counters, all zero, not stored
    data += rec(0x01000000, struct.pack("<3I", 4, 5, 6))
    data += rec(0x01A10000, struct.pack("<1q", 2 ** 40))
    assert parse_gcda(data) == [5, 0, 1, 0, 0, 2 ** 40]
    with pytest.raises(ValueError):
        parse_gcda(b"not a gcda file at all")


def test_bucket_classes():
    assert [bucket(n) for n in (1, 2, 3, 4, 7, 8, 15, 16, 31, 32, 127, 128, 10 ** 6)] == \
        [1, 2, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8]


@needs_gcov
def test_probe_reports_more_coverage_for_a_branch_reaching_input(cache_dir):
    with CobolCoverageProbe(program("calc.cob"), cache_dir=cache_dir, mode="gcov") as probe:
        assert probe.mode == "gcov"
        empty = probe.run(EMPTY)
        add = probe.run(ADD)
        sub = probe.run(SUB)
        twice = probe.run(TestCase(id="2", stdin=b"ADD00200010000125\nADD00200010000125\nEND\n"))
        again = probe.run(ADD)
        assert empty.valid and add.valid
        assert empty.covered < add.covered               # strictly more arcs reached
        assert add.covered != sub.covered                # different branches of the EVALUATE
        assert add.signature == again.signature          # deterministic per input
        assert twice.covered == add.covered and twice.signature != add.signature     # hit counts differ
        # the observation is the program's normal behaviour
        assert add.observation.stdout.startswith(b"ADD      20.00       2.50 100\n")
        lc = probe.line_coverage()
        assert lc.runs == 5 and lc.executable_lines and 0 < lc.line_percent < 100
        assert set(lc.covered_lines) < set(lc.executable_lines)
        # line numbers are COBOL source lines: 66 is "ADD WS-AMOUNT WS-TAX TO WS-TOTAL",
        # 79 ("MOVE 0 TO WS-TOTAL" under WHEN "RST") was never reached
        assert 66 in lc.covered_lines and 79 in lc.missed_lines
        d = lc.to_dict()
        assert d["mode"] == "gcov" and d["lines_executable"] == len(lc.executable_lines)


@needs_gcov
def test_probe_measures_any_suite(cache_dir):
    with CobolCoverageProbe(program("calc.cob"), cache_dir=cache_dir) as probe:
        nothing = probe.measure([])
        small = probe.measure([EMPTY])
        bigger = probe.measure([EMPTY, ADD, SUB])
        assert nothing.line_percent == 0 and nothing.runs == 0
        assert set(small.covered_lines) < set(bigger.covered_lines)
        assert small.executable_lines == bigger.executable_lines == nothing.executable_lines
        assert bigger.runs == 3 and small.runs == 1      # measure() starts from zero each time


@needs_gcov
def test_guided_search_beats_pure_random_on_coverage(cache_dir):
    spec = extract_input_spec(program("calc.cob"))
    with CobolCoverageProbe(program("calc.cob"), cache_dir=cache_dir) as probe:
        random_cov = probe.measure(generate("random", spec, 150, seed=0))
        probe.reset()
        gen = generate("coverage", spec, 150, seed=0, feedback=probe.signature)
        cases = list(gen)
        guided_cov = probe.line_coverage()
    assert len(cases) == 150 and gen.corpus
    # pure random never produces the command codes, so the EVALUATE branches stay dark
    assert guided_cov.line_percent > random_cov.line_percent + 10
    assert guided_cov.runs == 150


@needs_gcov
def test_probe_timeout_gives_no_feedback(tmp_path, cache_dir):
    from test_difftest_targets import LOOP_COB
    src = tmp_path / "looper.cob"
    src.write_text(LOOP_COB)
    with CobolCoverageProbe(str(src), cache_dir=cache_dir, timeout=0.7) as probe:
        assert probe.signature(TestCase(id="h", stdin=b"LOOP\n")) is None
        sig = probe.signature(TestCase(id="ok", stdin=b"OK\n"))
        assert sig and probe.runs == 1


@needs_cobc
def test_trace_fallback_probe(cache_dir):
    with CobolCoverageProbe(program("calc.cob"), cache_dir=cache_dir, mode="trace") as probe:
        empty = probe.run(EMPTY)
        add = probe.run(ADD)
        assert empty.valid and add.valid and empty.covered < add.covered
        lc = probe.line_coverage()
        assert lc.mode == "trace" and lc.executable_lines is None and lc.line_percent is None
        assert 66 in lc.covered_lines and 79 not in lc.covered_lines
        assert add.observation.stdout.startswith(b"ADD      20.00")     # trace goes to a file


def test_probe_rejects_unknown_mode():
    with pytest.raises(ValueError):
        CobolCoverageProbe(program("calc.cob"), mode="magic")
