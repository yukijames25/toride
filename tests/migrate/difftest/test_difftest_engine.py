import json
import os

import pytest

from conftest import (CALC_BUGS, FILESUM_BUGS, make_variant, needs_cobc, needs_gcov, needs_java,
                      program)
from toride.migrate.difftest.coverage import CobolCoverageProbe
from toride.migrate.difftest.engine import DiffReport, differential_test, minimize_case, save_failures
from toride.migrate.difftest.generators import STRATEGIES, generate
from toride.migrate.difftest.inputspec import extract_input_spec
from toride.migrate.difftest.targets import CobolTarget, CommandTarget, JavaTarget, PythonTarget
from toride.migrate.difftest.testcase import TestCase, load_cases

BUDGET = 300
SEED = 0


@pytest.fixture(scope="module")
def suites(cache_dir):
    """The three generated suites for both sample programs (built once)."""
    if not (CobolCoverageProbe and __import__("shutil").which("cobc") and __import__("shutil").which("gcov")):
        pytest.skip("cobc + gcov needed")
    out = {}
    for name in ("calc", "filesum"):
        spec = extract_input_spec(program(name + ".cob"))
        with CobolCoverageProbe(program(name + ".cob"), cache_dir=cache_dir) as probe:
            for strategy in STRATEGIES:
                probe.reset()
                out[name, strategy] = list(generate(strategy, spec, BUDGET, SEED, feedback=probe.signature))
    return out


@pytest.fixture(scope="module")
def references(cache_dir):
    if not __import__("shutil").which("cobc"):
        pytest.skip("cobc needed")
    refs = {n: CobolTarget(program(n + ".cob"), cache_dir=cache_dir).prepare() for n in ("calc", "filesum")}
    yield refs
    for r in refs.values():
        r.close()


# ----------------------------------------------------- faithful: no difference
@pytest.mark.parametrize("name", ["calc", "filesum"])
def test_faithful_python_shows_no_difference(name, suites, references):
    with PythonTarget(program(name + ".py")) as cand:
        for strategy in STRATEGIES:
            rep = differential_test(references[name], cand, suites[name, strategy])
            assert rep.total == len(suites[name, strategy]) > 100
            assert rep.ok and rep.different == 0 and rep.failures == [], rep.render()
            assert rep.equal + rep.reference_timeout + rep.reference_error == rep.total
            assert rep.reference_timeout == 0
            assert rep.by_origin[strategy]["total"] == rep.total


@pytest.mark.parametrize("name", ["calc", "filesum"])
def test_faithful_python_survives_malformed_input(name, references):
    spec = extract_input_spec(program(name + ".cob"))
    cases = list(generate("random", spec, 300, seed=11, malformed_rate=0.5, literal_rate=0.3))
    with PythonTarget(program(name + ".py")) as cand:
        rep = differential_test(references[name], cand, cases)
    assert rep.ok, rep.render()
    assert rep.compared >= 280            # a few runs die in libcob (0x03 -> SIGINT) and are set aside


@needs_java
def test_faithful_java_shows_no_difference(suites, references, cache_dir):
    with JavaTarget(program("calc_java"), cache_dir=cache_dir) as cand:
        for strategy in STRATEGIES:
            rep = differential_test(references["calc"], cand, suites["calc", strategy])
            assert rep.ok and rep.equal == rep.total > 100, rep.render()


# ------------------------------------------------- seeded bugs: must be found
def detection(reference, candidate, suites, name):
    return {s: differential_test(reference, candidate, suites[name, s], minimize=False).different
            for s in STRATEGIES}


@pytest.mark.parametrize("bug", sorted(CALC_BUGS))
def test_calc_bug_is_detected(bug, suites, references, tmp_path):
    old, new = CALC_BUGS[bug]
    mod = make_variant(program("calc.py"), str(tmp_path / f"calc_{bug}.py"), old, new)
    with PythonTarget(mod) as cand:
        found = detection(references["calc"], cand, suites, "calc")
    assert any(found.values()), f"{bug} not detected by any strategy: {found}"
    if bug == "threshold":
        # reachable only when the amount is exactly 1000.00: the boundary
        # strategy must be the one that hits it; blind random input cannot
        assert found["boundary"] > 0 and found["random"] == 0


@pytest.mark.parametrize("bug", sorted(FILESUM_BUGS))
def test_filesum_bug_is_detected(bug, suites, references, tmp_path):
    old, new = FILESUM_BUGS[bug]
    mod = make_variant(program("filesum.py"), str(tmp_path / f"filesum_{bug}.py"), old, new)
    with PythonTarget(mod) as cand:
        found = detection(references["filesum"], cand, suites, "filesum")
    assert any(found.values()), f"{bug} not detected by any strategy: {found}"
    assert found["boundary"] > 0


@needs_java
def test_java_banker_rounding_is_detected(suites, references, tmp_path, cache_dir):
    make_variant(program("calc_java/Main.java"), str(tmp_path / "j" / "Main.java"),
                 "ROUNDING = RoundingMode.HALF_UP;", "ROUNDING = RoundingMode.HALF_EVEN;")
    with JavaTarget(str(tmp_path / "j"), cache_dir=cache_dir) as cand:
        rep = differential_test(references["calc"], cand, suites["calc", "boundary"])
    assert rep.different > 0 and not rep.ok
    assert rep.channels.get("stdout", 0) == rep.different      # only the printed tax differs


# ------------------------------------------- report, minimization, regression
def test_report_json_minimization_and_saved_failures(suites, references, tmp_path):
    old, new = FILESUM_BUGS["no_truncation"]
    mod = make_variant(program("filesum.py"), str(tmp_path / "bug.py"), old, new)
    cases = suites["filesum", "random"]
    with PythonTarget(mod) as cand:
        rep = differential_test(references["filesum"], cand, cases, max_minimize=3, max_failures=5)
        assert rep.different > 5
        assert len(rep.failures) == 5 and rep.failures_omitted == rep.different - 5
        assert rep.channels == {"file": rep.different}
        f = rep.failures[0]
        assert f.kind == "different" and f.diff.channel_names == ["file:REPORT.DAT"]
        assert f.diff.channels[0].offset is not None and f.diff.channels[0].line >= 1
        # minimized: fewer records, still failing
        assert f.minimized is not None and f.minimized.size() < f.case.size()
        assert f.minimized.files["SALES.DAT"].count(b"\n") == 1
        assert rep.failures[4].minimized is None                 # only the first 3 are minimized
        text = rep.render()
        assert "minimized to" in text and "file:REPORT.DAT" in text

        d = json.loads(rep.to_json())
        assert d["total"] == len(cases) and d["different"] == rep.different and d["ok"] is False
        assert d["equal"] + d["different"] + d["reference_timeout"] + d["reference_error"] == d["total"]
        assert "not a proof" in d["note"]
        assert d["failures"][0]["case"]["id"] == f.case.id
        assert TestCase.from_dict(d["failures"][0]["minimized_case"]) == f.minimized

        paths = save_failures(rep, tmp_path / "regress")
        assert len(paths) == 5 + 3                               # 3 minimized + their originals
        saved = TestCase.load(os.path.join(tmp_path, "regress", f.case.id + ".json"))
        assert saved.files == f.minimized.files and saved.id == f.case.id
        orig = load_cases(os.path.join(tmp_path, "regress", f.case.id + ".orig.json"))[0]
        assert orig == f.case
        # the saved regression case still separates the two programs ...
        again = differential_test(references["filesum"], cand, [saved], minimize=False)
        assert again.different == 1
    # ... and passes on the faithful translation
    with PythonTarget(program("filesum.py")) as good:
        assert differential_test(references["filesum"], good, [saved]).ok


def test_minimize_case_directly():
    ref = CommandTarget(["sh", "-c", "cat"])
    cand = CommandTarget(["sh", "-c", "sed 's/BUG/bug/'"])
    lines = [b"line %d\n" % i for i in range(40)]
    lines[27] = b"has BUG here\n"
    case = TestCase(id="big", stdin=b"".join(lines))
    with ref, cand:
        small, diff = minimize_case(ref, cand, case, max_runs=60)
        assert small.stdin == b"has BUG here\n" and small.id == "big-min"
        assert diff.channels[0].offset == 4
        assert minimize_case(ref, cand, TestCase(id="one", stdin=b"BUG\n")) is None      # already minimal


def test_reference_timeouts_and_candidate_failures_are_counted():
    ref = CommandTarget(["sh", "-c", 'read x; if [ "$x" = hang ]; then sleep 30; fi; echo "$x"'], timeout=0.5)
    cand = CommandTarget(["sh", "-c", 'read x; if [ "$x" = slow ]; then sleep 30; fi; '
                                      'if [ "$x" = die ]; then kill -9 $$; fi; echo "$x"'], timeout=0.5)
    cases = [TestCase(id=n, origin="manual", stdin=n.encode() + b"\n") for n in ("a", "hang", "slow", "die", "b")]
    with ref, cand:
        rep = differential_test(ref, cand, cases)
    assert (rep.total, rep.equal, rep.different) == (5, 2, 2)
    assert rep.reference_timeout == 1                 # not comparable, candidate not run
    assert rep.candidate_timeout == 1 and rep.candidate_error == 1
    assert sorted(f.kind for f in rep.failures) == ["candidate-error", "candidate-timeout"]
    assert not rep.ok
    assert rep.by_origin == {"manual": {"total": 5, "equal": 2, "different": 2, "reference_timeout": 1}}


def test_stop_after_and_lazy_iterables():
    produced = []

    def lazy():
        for i in range(1000):
            produced.append(i)
            yield TestCase(id=str(i), stdin=b"x")

    with CommandTarget(["sh", "-c", "echo a"]) as ref, CommandTarget(["sh", "-c", "echo b"]) as cand:
        rep = differential_test(ref, cand, lazy(), stop_after=3, chunk_size=8, minimize=False)
    assert rep.different == 8 and len(produced) == 8      # stopped after the first chunk


def test_merge_reports():
    a = DiffReport(total=3, equal=2, different=1, by_origin={"random": {"total": 3}}, channels={"stdout": 1})
    b = DiffReport(total=2, equal=2, by_origin={"random": {"total": 1}, "boundary": {"total": 1}})
    a.merge(b)
    assert (a.total, a.equal, a.different) == (5, 4, 1)
    assert a.by_origin == {"random": {"total": 4}, "boundary": {"total": 1}}
