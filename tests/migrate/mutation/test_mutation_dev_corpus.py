"""Dev corpus: enough mutants per program, and the selected ones are not stillborn."""
import glob
import os

import pytest

import mut_util as U
from toride.migrate import mutation as M
from toride.migrate.cobol import UnsupportedFeature
from toride.migrate.cobol import parse_file as _parse_file
from toride.migrate.difftest import load_samples



def parse_file(path):
    """A program the front end refuses has no IR and so nothing to mutate (it is
    outside metric 2 by definition): skip it, visibly."""
    try:
        return _parse_file(path)
    except UnsupportedFeature as e:
        pytest.skip("front end does not accept %s: %s" % (os.path.basename(path), e))


DEV = sorted(glob.glob(os.path.join(U.DEV, "*", "*.cob")))
IDS = [os.path.basename(p)[:-4] for p in DEV]
SAMPLE = 5
JAVA_BUILDS = 2


def test_dev_corpus_present():
    assert len(DEV) == 12


@pytest.mark.parametrize("path", DEV, ids=IDS)
def test_enough_mutants(path):
    ms = M.enumerate_mutants(parse_file(path))
    assert len(ms) >= 15 and len({m.operator for m in ms}) >= 5
    assert len(M.select_mutants(ms)) == 30


@pytest.mark.skipif(not U.HAVE_PYGEN, reason="Python back end missing")
@pytest.mark.parametrize("path", DEV, ids=IDS)
def test_every_mutant_generates_python(path, tmp_path):
    prog = parse_file(path)
    for k, m in enumerate(M.enumerate_mutants(prog, include_rt=True)):
        M.materialize(prog, m, tmp_path / str(k), "python")       # raises if stillborn


@pytest.mark.parametrize("path", DEV, ids=IDS)
def test_every_mutant_generates_java(path, tmp_path):
    prog = parse_file(path)
    for k, m in enumerate(M.enumerate_mutants(prog)):
        M.materialize(prog, m, tmp_path / str(k), "java")


@pytest.mark.skipif(not U.HAVE_PYGEN, reason="Python back end missing")
@pytest.mark.parametrize("path", DEV, ids=IDS)
def test_selected_mutants_start_python(path, tmp_path):
    prog = parse_file(path)
    case = load_samples(os.path.dirname(path))[:1]
    for k, m in enumerate(M.select_mutants(M.enumerate_mutants(prog), SAMPLE)):
        obs = U.run_candidate(M.materialize(path, m, tmp_path / str(k), "python"), "python", case)
        assert obs and not obs[0].timed_out, m.id
        assert obs[0].error is None or "import" not in obs[0].error.lower(), (m.id, obs[0].error)


@pytest.mark.skipif(not U.HAVE_JAVA, reason="javac/java not installed")
@pytest.mark.parametrize("path", DEV, ids=IDS)
def test_selected_mutants_build_java(path, tmp_path):
    prog = parse_file(path)
    case = load_samples(os.path.dirname(path))[:1]
    for k, m in enumerate(M.select_mutants(M.enumerate_mutants(prog), JAVA_BUILDS)):
        obs = U.run_candidate(M.materialize(path, m, tmp_path / str(k), "java"), "java", case)  # javac
        assert obs and not obs[0].timed_out, m.id
