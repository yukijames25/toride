import json
import os
import subprocess
import sys

import pytest

from conftest import CALC_BUGS, ROOT, make_variant, needs_gcov, needs_java, program
from toride.migrate.difftest.samples import load_samples
from toride.migrate.difftest.testcase import TestCase


def cli(*args, cache_dir):
    env = dict(os.environ, TORIDE_CACHE_DIR=cache_dir, PYTHONPATH=ROOT)
    return subprocess.run([sys.executable, "-m", "toride.migrate.difftest", *args],
                          capture_output=True, text=True, env=env, cwd=ROOT, timeout=600)


def make_samples(root):
    (root / "sample" / "files").mkdir(parents=True)
    (root / "sample" / "stdin.txt").write_bytes(b"ADD00200010000125\nEND\n")
    (root / "sample" / "files" / "EXTRA.DAT").write_bytes(b"\x81\x40")
    (root / "sample" / "expected.stdout").write_bytes(b"ignored")
    for n, data in (("1", b"SUB00100001000050\nEND\n"), ("2", b"RST\nADD00101000001000\nEND\n"), ("10", b"")):
        (root / "samples_extra" / n).mkdir(parents=True)
        (root / "samples_extra" / n / "stdin.txt").write_bytes(data)
    return str(root)


def test_load_samples_layout(tmp_path):
    cases = load_samples(make_samples(tmp_path / "PROG"))
    assert [c.id for c in cases] == ["sample-main", "sample-extra-1", "sample-extra-2", "sample-extra-10"]
    assert all(c.origin == "sample" for c in cases)
    assert cases[0].stdin == b"ADD00200010000125\nEND\n" and cases[0].files == {"EXTRA.DAT": b"\x81\x40"}
    assert cases[3].stdin == b"" and cases[1].files == {}
    assert load_samples(tmp_path / "nothing-here") == []


@needs_gcov
def test_cli_no_difference_exit_0_and_json(tmp_path, cache_dir):
    out = tmp_path / "report.json"
    r = cli("--cobol", program("calc.cob"), "--python", program("calc.py"), "--strategy", "all",
            "--budget", "120", "--seed", "3", "--samples", make_samples(tmp_path / "PROG"),
            "--json", str(out), cache_dir=cache_dir)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "NO DIFFERENCE OBSERVED" in r.stdout and "not a proof of equivalence" in r.stdout
    d = json.loads(out.read_text())
    assert list(d["strategies"]) == ["sample", "random", "boundary", "coverage"]
    assert d["strategies"]["sample"]["total"] == 4
    for s in ("random", "boundary", "coverage"):
        e = d["strategies"][s]
        assert e["total"] == 120 and e["different"] == 0
        assert e["cobol_coverage"]["line_percent"] > 20
    assert d["summary"]["total"] == 364 and d["summary"]["ok"] is True and d["probe"] == "gcov"
    # with the samples as seeds the guided search covers at least what blind random covers
    assert d["strategies"]["coverage"]["cobol_coverage"]["line_percent"] >= \
        d["strategies"]["random"]["cobol_coverage"]["line_percent"]


@needs_gcov
def test_cli_difference_exit_1_and_saved_cases(tmp_path, cache_dir):
    old, new = CALC_BUGS["banker"]
    bad = make_variant(program("calc.py"), str(tmp_path / "bad.py"), old, new)
    out = tmp_path / "r.json"
    r = cli("--cobol", program("calc.cob"), "--python", bad, "--strategy", "boundary", "--budget", "300",
            "--json", str(out), "--save-failures", str(tmp_path / "fail"), "-q", cache_dir=cache_dir)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "DIFFERENCES FOUND" in r.stdout and "[stdout] first difference" in r.stdout
    d = json.loads(out.read_text())
    assert d["strategies"]["boundary"]["different"] > 0
    saved = sorted(os.listdir(tmp_path / "fail"))
    assert saved and all(n.endswith(".json") for n in saved)
    assert TestCase.load(tmp_path / "fail" / saved[0]).origin == "boundary"


def test_cli_setup_errors_exit_2(tmp_path, cache_dir):
    r = cli("--cobol", str(tmp_path / "missing.cob"), "--python", program("calc.py"), cache_dir=cache_dir)
    assert r.returncode == 2 and "setup error" in r.stderr
    r = cli("--cobol", program("calc.cob"), "--python", str(tmp_path / "missing.py"),
            "--strategy", "random", "--budget", "5", cache_dir=cache_dir)
    assert r.returncode == 2 and "setup error" in r.stderr
    bad = tmp_path / "bad.cob"
    bad.write_text("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. B.\n       PROCEDURE DIVISION.\n"
                   "           MOVE 1 TO NOWHERE.\n")
    r = cli("--cobol", str(bad), "--python", program("calc.py"), "--budget", "5", cache_dir=cache_dir)
    assert r.returncode == 2


@pytest.mark.skipif(not __import__("shutil").which("cobc"), reason="cobc not installed")
def test_cli_cmd_target_and_single_strategy(tmp_path, cache_dir):
    r = cli("--cobol", program("calc.cob"), "--strategy", "random", "--budget", "60", "--malformed-rate", "0.3",
            "--no-coverage-report", "--cmd", sys.executable, program("calc.py"), cache_dir=cache_dir)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[random] 60 cases" in r.stderr


@needs_java
@needs_gcov
def test_cli_java_target(tmp_path, cache_dir):
    r = cli("--cobol", program("calc.cob"), "--java", program("calc_java"), "--main-class", "Main",
            "--strategy", "coverage", "--budget", "100", cache_dir=cache_dir)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[coverage] 100 cases: 100 equal" in r.stderr


def test_cli_print_spec(cache_dir):
    r = cli("--cobol", program("filesum.cob"), "--python", program("filesum.py"), "--print-spec",
            cache_dir=cache_dir)
    assert r.returncode == 0
    d = json.loads(r.stdout)
    assert d["files"][0]["file_name"] == "SALES.DAT" and d["accepts"][0]["target"] == "WS-PARM"
