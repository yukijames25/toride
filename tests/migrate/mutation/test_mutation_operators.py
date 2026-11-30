"""Every operator: enumerated on its fixture, generates + builds, changes the
behaviour for a hand-picked input, and the unmutated program still matches cobc."""
import pytest

import mut_util as U
from toride.migrate import mutation as M

pytestmark = pytest.mark.skipif(not U.HAVE_COBC, reason="cobc (GnuCOBOL) not installed")
LANGS = [pytest.param("python", marks=pytest.mark.skipif(not U.HAVE_PYGEN, reason="Python back end missing")),
         pytest.param("java", marks=pytest.mark.skipif(not U.HAVE_JAVA, reason="javac/java not installed"))]
JAVA_BUILDS_PER_OPERATOR = 8      # javac is slow: Java stops at the first killed mutant; Python runs all


def test_every_operator_has_a_fixture():
    assert set(U.OPERATOR_FIXTURE) == set(M.OPERATOR_IDS)
    assert set(U.RT_FIXTURE) == set(M.RT_IDS)
    assert len(set(M.OPERATOR_IDS)) == len(M.OPERATOR_IDS)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("name", sorted(U.INPUTS))
def test_unmutated_program_matches(name, lang, tmp_path):
    path = M.materialize(U.source(name), None, tmp_path, lang)
    assert U.differing(name, path, lang) == 0


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("operator", M.OPERATOR_IDS)
def test_operator_changes_behaviour(operator, lang, tmp_path):
    name = U.OPERATOR_FIXTURE[operator]
    prog = U.program(name)
    before = prog.to_json()
    mutants = [m for m in M.enumerate_mutants(prog) if m.operator == operator]
    assert mutants, "operator %s not enumerated on %s" % (operator, name)
    if lang == "java":
        mutants = mutants[:JAVA_BUILDS_PER_OPERATOR]
    killed = []
    for k, m in enumerate(mutants):
        assert m.target == "ir" and m.id.startswith(operator + "@L") and m.line > 0
        path = M.materialize(prog, m, tmp_path / str(k), lang)      # generates
        if U.differing(name, path, lang):                           # builds, runs, compares
            killed.append(m.id)
            if lang == "java":
                break
    assert killed, "no %s mutant of %s differs from the original" % (operator, name)
    assert prog.to_json() == before


@pytest.mark.skipif(not U.HAVE_PYGEN, reason="Python back end missing")
@pytest.mark.parametrize("operator", M.RT_IDS)
def test_rt_mutant_changes_behaviour(operator, tmp_path):
    name = U.RT_FIXTURE[operator]
    prog = U.program(name)
    (m,) = [m for m in M.enumerate_rt_mutants(prog) if m.operator == operator]
    assert m.target == "python-rt" and m.id == operator + "@L0#0"
    path = M.materialize(prog, m, tmp_path, "python")
    assert U.differing(name, path, "python") > 0
    with pytest.raises(ValueError):
        M.materialize(prog, m, tmp_path / "j", "java")
    with pytest.raises(ValueError):
        M.apply_mutant(prog, m)
    # the runtime in the package itself is untouched
    from toride.migrate.runtime.python import toride_rt
    assert "toride.migrate.mutation" not in open(toride_rt.__file__.rstrip("c")).read()
