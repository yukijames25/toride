"""Every sample parses, round-trips through JSON, and is valid for the real compiler."""
import glob
import json
import os
import subprocess
import sys

import pytest

from toride.migrate.cobol import ir, parse_file

from cobol_fe_util import REPO, SAMPLES, compile_cobol

SAMPLE_FILES = sorted(glob.glob(os.path.join(SAMPLES, "*.cob")))


def test_samples_exist():
    assert len(SAMPLE_FILES) >= 7


@pytest.mark.parametrize("path", SAMPLE_FILES, ids=os.path.basename)
def test_parse_and_roundtrip(path):
    prog = parse_file(path)
    text = prog.to_json()
    again = ir.Program.from_json(text)
    assert again.to_dict() == prog.to_dict()
    assert json.loads(text)["kind"] == "Program"
    for i, it in enumerate(prog.items):
        assert it.id == i
        for c in it.children:
            assert prog.items[c].parent == i
    for node in ir.walk(prog.sections):
        if isinstance(node, ir.Sentence):
            for st in node.statements:
                assert st.line > 0
        if hasattr(node, "line"):
            assert node.line > 0, node


@pytest.mark.parametrize("path", SAMPLE_FILES, ids=os.path.basename)
def test_compiles_with_cobc(path, tmp_path):
    r = compile_cobol(path, str(tmp_path / "prog"))
    assert r.returncode == 0, r.stderr


def test_samples_cover_every_node_type():
    seen = set()
    for path in SAMPLE_FILES:
        for node in ir.walk(parse_file(path)):
            seen.add(node.kind)
    missing = set(ir._REGISTRY) - seen
    assert not missing, sorted(missing)


def test_dump_cli(tmp_path):
    env = dict(os.environ, PYTHONPATH=REPO)
    r = subprocess.run([sys.executable, "-m", "toride.migrate.cobol.dump",
                        os.path.join(SAMPLES, "format.cob")],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["program_id"] == "FORMAT"
    bad = tmp_path / "bad.cob"
    bad.write_text("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. BAD.\n"
                   "       PROCEDURE DIVISION.\n           CALL \"X\".\n")
    r = subprocess.run([sys.executable, "-m", "toride.migrate.cobol.dump", str(bad)],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2
    assert "CALL" in r.stderr and "line 4" in r.stderr
    assert r.stdout == ""
