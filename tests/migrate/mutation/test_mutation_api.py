"""enumerate / apply / select / CLI: determinism, one site, no in-place change."""
import json
import os
import subprocess
import sys

import pytest

import mut_util as U
from toride.migrate import mutation as M
from toride.migrate.cobol import ir, parse_file

NAMES = sorted(U.INPUTS)


@pytest.mark.parametrize("name", NAMES)
def test_enumeration_is_deterministic_and_ids_unique(name):
    a = M.enumerate_mutants(parse_file(U.source(name)))
    b = M.enumerate_mutants(parse_file(U.source(name)))
    assert a == b and a
    assert len({m.id for m in a}) == len(a)
    for m in a:
        op, rest = m.id.split("@L")
        assert op == m.operator and op in M.OPERATOR_IDS
        assert int(rest.split("#")[0]) == m.line
    assert not any(m.id.startswith("RT-") for m in a)
    rt = M.enumerate_mutants(parse_file(U.source(name)), include_rt=True)
    assert rt[:len(a)] == a and all(m.target == "python-rt" for m in rt[len(a):])


@pytest.mark.parametrize("name", NAMES)
def test_apply_changes_a_copy_only_and_gives_valid_ir(name):
    prog = U.program(name)
    before = prog.to_json()
    for m in M.enumerate_mutants(prog):
        mutated = M.apply_mutant(prog, m)
        assert mutated is not prog
        text = mutated.to_json()
        assert text != before, m.id                       # something changed
        assert ir.Program.from_json(text).to_json() == text  # still serialisable IR
        assert M.apply_mutant(prog, m.id).to_json() == text  # by id, reproducible
        # layout invariants after a possible re-layout
        for it in mutated.items:
            assert it.id == mutated.items.index(it)
            root = mutated.items[it.record]
            span = it.length * max(it.occurs, 1)
            if not it.dims or it.occurs:
                outer = sum((d.count - 1) * d.stride for d in it.dims[:-1 if it.occurs else None])
                assert it.offset + outer + span <= root.storage_length, (m.id, it.name)
    assert prog.to_json() == before
    with pytest.raises(KeyError):
        M.apply_mutant(prog, "ROUND-DROP@L9999#0")


def test_shared_ref_nodes_are_not_mutated():
    prog = parse_file(U.source("mutstr"))
    shared = [n for n in ir.walk(prog.sections) if isinstance(n, ir.Ref)]
    snap = [n.to_dict() for n in shared]
    for m in M.enumerate_mutants(prog):
        M.apply_mutant(prog, m)
    assert [n.to_dict() for n in shared] == snap


def test_layout_safe_resize_keeps_io_records():
    prog = U.program("mutfile")
    for m in M.enumerate_mutants(prog):
        mutated = M.apply_mutant(prog, m)
        assert mutated.files[0].record_length == prog.files[0].record_length, m.id
        rec = mutated.items[mutated.files[0].records[0]]
        assert rec.length == 20 and rec.storage_length == 20
    # the FILLER after OUT-NAME absorbs the byte
    m = [m for m in M.enumerate_mutants(prog) if m.operator == "ALNUM-LEN" and "OUT-NAME" in m.description]
    assert m and "FILLER" in m[0].description


def _fake(n_by_op):
    return [M.Mutant("%s@L%d#0" % (op, i + 1), op, i + 1, "x") for op, n in n_by_op.items() for i in range(n)]


def test_select_is_stratified_and_deterministic():
    ms = _fake({"A": 40, "B": 3, "C": 1, "D": 10})
    sel = M.select_mutants(ms, 30)
    assert sel == M.select_mutants(list(reversed(ms)), 30) == M.select_mutants(ms, 30, seed=20261201)
    assert len(sel) == 30 and len(set(sel)) == 30
    count = {op: sum(1 for m in sel if m.operator == op) for op in "ABCD"}
    assert count == {"A": 16, "B": 3, "C": 1, "D": 10}       # small strata are taken whole
    assert {m.operator for m in sel[:4]} == set("ABCD")       # round-robin: one of each first
    assert M.select_mutants(ms, 30, seed=1) != sel
    assert M.select_mutants(ms, 100) != ms and sorted(M.select_mutants(ms, 100), key=lambda m: m.id) == \
        sorted(ms, key=lambda m: m.id)
    assert M.select_mutants([], 30) == []
    # a prefix property: a smaller k is a prefix of a larger one
    assert M.select_mutants(ms, 10) == sel[:10]


def test_select_on_a_real_program_covers_every_operator():
    ms = M.enumerate_mutants(U.program("mutnum"))
    sel = M.select_mutants(ms)
    assert len(sel) == 30
    assert {m.operator for m in sel} == {m.operator for m in ms}


def _cli(*args):
    env = dict(os.environ, PYTHONPATH=U.ROOT)
    return subprocess.run([sys.executable, "-m", "toride.migrate.mutation", *args],
                          capture_output=True, text=True, env=env, cwd=U.ROOT)


def test_cli_list_and_materialize(tmp_path):
    r = _cli("list", U.source("mutnum"), "--json")
    assert r.returncode == 0, r.stderr
    listed = json.loads(r.stdout)
    assert [d["id"] for d in listed] == [m.id for m in M.enumerate_mutants(U.program("mutnum"))]
    assert set(listed[0]) == {"id", "operator", "line", "description", "target"}
    r = _cli("list", U.source("mutnum"))
    assert r.returncode == 0 and listed[0]["id"] in r.stdout
    r = _cli("materialize", U.source("mutnum"), listed[0]["id"], "-o", str(tmp_path / "j"), "--lang", "java")
    assert r.returncode == 0, r.stderr
    assert os.path.isfile(tmp_path / "j" / "Main.java") and os.path.isfile(tmp_path / "j" / "TorideRt.java")
    if U.HAVE_PYGEN:
        r = _cli("materialize", U.source("mutnum"), listed[0]["id"], "-o", str(tmp_path / "p"))
        assert r.returncode == 0, r.stderr
        assert os.path.isfile(r.stdout.strip()) and os.path.isfile(tmp_path / "p" / "toride_rt.py")
    r = _cli("materialize", U.source("mutnum"), "NOPE@L1#0", "-o", str(tmp_path / "x"))
    assert r.returncode == 1
