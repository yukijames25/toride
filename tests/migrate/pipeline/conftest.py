"""Fixtures for the migrate pipeline tests.

TINY.cob is translated once by the bundled Java back end; the "wrong" translation is the same
code with ONE output literal changed (it only shows on inputs starting with "A").
"""
import os
import shutil
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = os.path.join(HERE, "programs")
DEV = os.path.join(ROOT, "eval", "corpus", "dev")
FAKE = os.path.join(HERE, "fake_translator.py")
HAVE_COBC = shutil.which("cobc") is not None
HAVE_JAVA = shutil.which("javac") is not None and shutil.which("java") is not None

needs_cobc = pytest.mark.skipif(not HAVE_COBC, reason="cobc (GnuCOBOL) not installed")
needs_java = pytest.mark.skipif(not HAVE_JAVA, reason="javac/java not installed")
needs_both = pytest.mark.skipif(not (HAVE_COBC and HAVE_JAVA), reason="cobc + javac/java not installed")


def python_backend_available() -> bool:
    try:
        from toride.migrate.backends.python.gen import translate_file  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture(scope="session")
def tiny():
    return os.path.join(PROGRAMS, "TINY.cob")


@pytest.fixture(scope="session")
def translations(tmp_path_factory):
    """(right_root, wrong_root): each holds TINY/java/{Main.java,TorideRt.java}."""
    from toride.migrate.backends.java.gen import translate_file
    base = tmp_path_factory.mktemp("prepared")
    right = base / "right" / "TINY" / "java"
    wrong = base / "wrong" / "TINY" / "java"
    translate_file(os.path.join(PROGRAMS, "TINY.cob"), str(right))
    shutil.copytree(right, wrong)
    main = wrong / "Main.java"
    text = main.read_text(encoding="utf-8")
    assert text.count('lit("ALPHA:")') == 1
    main.write_text(text.replace('lit("ALPHA:")', 'lit("ALPHa:")'), encoding="utf-8")
    return str(base / "right"), str(base / "wrong")


@pytest.fixture
def run_cli(tmp_path):
    """run_cli([...]) -> (exit code, run dir, PluginResult dict of the first result file)."""
    import json
    from toride import cli

    counter = [0]

    def _run(argv, name=None):
        counter[0] += 1
        out = tmp_path / f"run{counter[0]}"
        try:
            rc = cli.main([argv[0], "--out", str(out), *argv[1:]])
        except SystemExit as e:
            return e.code, str(out), None
        with open(out / f"{name or argv[0]}.result.json", encoding="utf-8") as fh:
            return rc, str(out), json.load(fh)
    return _run
