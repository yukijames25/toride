"""Fast unit tests for the pure parts of eval/scripts (no long runs, no heldout)."""
import copy
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPTS = os.path.join(ROOT, "eval", "scripts")
for p in (ROOT, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import evallib as E  # noqa: E402
import metric1_equivalence as M1  # noqa: E402
import metric1_public as MP  # noqa: E402
import metric2_mutation as M2  # noqa: E402
import summarize as SUM  # noqa: E402
from toride.migrate.difftest import Observation, TestCase  # noqa: E402


# ---- status classification -------------------------------------------------
def test_classify_metric1():
    assert E.classify(None, 10, 0) == "verified"
    assert E.classify(None, 10, 1) == "different"
    assert E.classify(None, 0, 0) == "not-compared"       # nothing comparable is not "verified"
    assert E.classify("unsupported", 0, 0) == "unsupported"
    assert E.classify("build-failed", None, None) == "build-failed"
    with pytest.raises(ValueError):
        E.classify("oops", 1, 0)


def test_classify_public():
    assert MP.classify(None, None) == "ran"
    assert MP.classify("unsupported", "translate") == "unsupported"
    assert MP.classify("build-failed", "parse") == "parse-error"
    assert MP.classify("build-failed", "build") == "build-failed"
    assert MP.classify("build-failed", "translate") == "build-failed"


def _m1_prog(name, status, equal, compared, comparable, h_status="verified"):
    return {"program": name, "status": status, "h_status": h_status,
            "candidate": {"unsupported_feature": "X" if status == "unsupported" else None, "error": None},
            "v": {"equal": equal, "compared": compared, "different": compared - equal, "channels": {}},
            "h": {"equal": 0, "compared": 0},
            "suite": {"v_reference_comparable": comparable, "h_reference_comparable": 5,
                      "v_sha256": "s-" + name, "v_cobol_line_coverage": {"line_percent": 90.0}}}


def test_metric1_summary_keeps_failures_in_denominator():
    s = M1.summarize([_m1_prog("A", "verified", 10, 10, 10),
                      _m1_prog("B", "different", 7, 10, 10),
                      _m1_prog("C", "unsupported", 0, 0, 10, h_status="unsupported")])
    assert s["verified_rate"] == {"n": 1, "d": 3, "rate": 0.3333}
    assert s["by_status"]["unsupported"] == 1 and s["unsupported_features"] == ["X"]
    assert s["v_case_agreement_compared"]["d"] == 20
    assert s["v_case_agreement_all_programs"] == {"n": 17, "d": 30, "rate": 0.5667}
    assert s["verified_and_h_no_difference"] == 1


# ---- suite caching ---------------------------------------------------------
def _stream(n=5):
    cases = [TestCase(id=f"rand-{i:06d}", origin="random", stdin=b"%d\n" % i, files={"F.DAT": bytes([i, 255])})
             for i in range(n)]
    refs = [Observation(stdout=b"out%d" % i, exit_code=i, files={"O": b"\x00\xff"}) for i in range(n)]
    refs[-1] = Observation(timed_out=True, error="timeout")
    s = E.Stream("random", n, 7, cases, refs, {"cobol_sha256": "abc"})
    s.meta["cases_sha256"] = E.cases_digest(cases)
    return s


def test_stream_roundtrip_and_invalidation(tmp_path):
    s = _stream()
    E.save_stream(str(tmp_path), s)
    assert os.path.basename(s.path) == "random-5-7.jsonl"
    got = E.load_stream(str(tmp_path), "random", 5, 7, expect={"cobol_sha256": "abc"})
    assert [c.to_json() for c in got.cases] == [c.to_json() for c in s.cases]
    assert [(o.stdout, o.exit_code, o.files, o.timed_out, o.error) for o in got.refs] == \
           [(o.stdout, o.exit_code, o.files, o.timed_out, o.error) for o in s.refs]
    assert got.comparable() == 4 and got.summary()["reference_timeout"] == 1
    # a changed COBOL source, a missing stream and tampered cases are all cache misses
    assert E.load_stream(str(tmp_path), "random", 5, 7, expect={"cobol_sha256": "other"}) is None
    assert E.load_stream(str(tmp_path), "random", 6, 7) is None
    with open(s.path, "a", encoding="ascii") as fh:
        fh.write(TestCase(id="x", stdin=b"x").to_json() + "\n")
    assert E.load_stream(str(tmp_path), "random", 5, 7) is None


def test_prefix_nests_and_cached_reference():
    s = _stream(6)
    assert [c.id for c in s.prefix(2).cases] == [c.id for c in s.prefix(4).cases[:2]]
    assert len(s.prefix(100).cases) == 6
    ref = E.CachedReference("/nonexistent.cob", [s])
    assert ref.run(s.cases[1]).stdout == b"out1"
    assert ref.run(s.cases[1].with_(id="other-id")).exit_code == 1      # keyed by content, not id
    assert ref.live_runs == 0
    assert E.stream_stem("samples", 99, 3) == "samples-0-0"
    assert E.v_keys(100, 1) == [("samples", 0, 0), ("random", 100, 1), ("boundary", 100, 1), ("coverage", 100, 1)]


def test_union_coverage():
    u = E.union_coverage([{"mode": "gcov", "runs": 1, "covered_lines": [1, 2], "executable_lines": [1, 2, 3, 4]},
                          None,
                          {"mode": "gcov", "runs": 2, "covered_lines": [2, 3], "executable_lines": [1, 2, 3, 4]}])
    assert u["lines_covered"] == 3 and u["line_percent"] == 75.0 and u["missed_lines"] == [4]
    assert E.union_coverage([None]) is None


def test_conformance_flags():
    assert E.conformance(seed=E.PROTOCOL_SEED, budget=1000)["protocol_conformant"]
    c = E.conformance(seed=1, budget=50, programs_filter=True)
    assert not c["protocol_conformant"] and len(c["deviations"]) == 3


# ---- metric 2: budgets ------------------------------------------------------
def test_combined_shares_and_nested_detection():
    assert M2.combined_shares(100) == {"random": 34, "boundary": 33, "coverage": 33}
    assert sum(M2.combined_shares(1000).values()) == 1000
    fd = {"samples": None, "random": 250, "boundary": None, "coverage": 40}
    assert not M2.detected(fd, "samples", 100)
    assert [M2.detected(fd, "random", b) for b in (100, 300, 1000)] == [False, True, True]
    assert M2.detected(fd, "coverage", 100) and not M2.detected(fd, "boundary", 1000)
    # combined at 100 sees only the first 33 coverage cases; at 300 the first 100
    assert [M2.detected(fd, "combined", b) for b in (100, 300, 1000)] == [False, True, True]
    assert M2.detected({"samples": 0}, "samples", 1)
    # detection is monotone in the budget
    for i in range(0, 1000, 37):
        hits = [M2.detected({"random": i}, "random", b) for b in (100, 300, 1000)]
        assert hits == sorted(hits)


def test_metric2_summary_denominators():
    def mut(i, op, fd, stillborn=False):
        return {"id": f"m{i}", "operator": op, "line": i, "description": "d", "stillborn": stillborn,
                "identical_to_original": False, "first_diff": {} if stillborn else {"1": fd, "2": fd}}
    none = {"samples": None, "random": None, "boundary": None, "coverage": None}
    progs = [{"program": "P", "enumerated": 9, "mutants": [
        mut(1, "A", {**none, "random": 5}), mut(2, "A", none), mut(3, "B", none, stillborn=True)]}]
    s = M2.summarize(progs, [10, 100], [1, 2])
    assert s["stillborn"] == 1 and s["mutants_in_denominator"] == 2
    assert s["per_strategy"]["random"]["10"] == {"n": 1, "d": 2, "rate": 0.5}
    assert s["per_strategy"]["combined"]["10"]["n"] == 0 and s["per_strategy"]["combined"]["100"]["n"] == 1
    assert [u["id"] for u in s["undetected_by_everything"]] == ["m2"]      # stays in the denominator
    assert s["per_operator"]["B"]["detected_by_any_strategy"]["d"] == 0
    assert s["spread_over_seeds"]["random"]["10"]["detected_per_seed"] == [1, 1]


# ---- summary rendering ------------------------------------------------------
def _m1_result(arm, lang, conformant=True):
    progs = [_m1_prog("A", "verified", 10, 10, 10), _m1_prog("B", "unsupported", 0, 0, 10, "unsupported")]
    return {"kind": "metric1_equivalence", "set": "dev", "arm": arm, "lang": lang, "budget": 1000,
            "seed": 20261201, "date": "2026-12-01T00:00:00+00:00", "protocol_conformant": conformant,
            "git": {"commit": "0123456789abcdef", "tracked_files_modified": 0},
            "summary": M1.summarize(progs), "programs": progs, "_file": f"m1-{arm}-{lang}.json"}


def test_summary_rendering_from_fixture():
    a, b = _m1_result("toride-rule", "python"), _m1_result("baseline", "python", conformant=False)
    text = SUM.render([a, b])
    row = next(l for l in text.splitlines() if l.startswith("| dev | toride-rule"))
    assert "1/2 (50.0%)" in row and "0123456789" in row and "20261201" in row and "| 1000 |" in row
    assert "dev **SMOKE** | baseline" in text
    assert "同一（ハッシュ一致）" in text
    assert "- 指標 1: dev / baseline / python" in text          # smoke runs do not count as measured
    assert "- 指標 1: dev / toride-rule / python" not in text
    assert "- 指標 2: heldout" in text and "| B | unsupported | X |" in text
    c = copy.deepcopy(b)
    c["programs"][0]["suite"]["v_sha256"] = "different-suite"
    assert "**不一致**: A" in SUM.render([a, c])
