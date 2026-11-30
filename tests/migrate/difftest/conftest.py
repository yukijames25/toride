"""Shared fixtures for the difftest tests."""
import os
import shutil
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

PROGRAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs")
HAVE_COBC = shutil.which("cobc") is not None
HAVE_JAVA = shutil.which("javac") is not None and shutil.which("java") is not None
HAVE_GCOV = shutil.which("gcov") is not None and shutil.which("gcc") is not None

needs_cobc = pytest.mark.skipif(not HAVE_COBC, reason="cobc (GnuCOBOL) not installed")
needs_java = pytest.mark.skipif(not HAVE_JAVA, reason="javac/java not installed")
needs_gcov = pytest.mark.skipif(not (HAVE_COBC and HAVE_GCOV), reason="cobc + gcc/gcov not installed")


def program(name: str) -> str:
    return os.path.join(PROGRAMS, name)


def make_variant(src: str, dst: str, old: str, new: str) -> str:
    """Copy ``src`` to ``dst`` with exactly one deliberate change (a seeded bug)."""
    with open(src, "r", encoding="utf-8") as fh:
        text = fh.read()
    assert text.count(old) == 1, f"{old!r} must occur exactly once in {src}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(text.replace(old, new))
    return dst


# the seeded semantic differences (what a careless translation gets wrong)
CALC_BUGS = {
    "banker": ("ROUNDING = ROUND_HALF_UP", "ROUNDING = ROUND_HALF_EVEN"),
    "no_truncation": ("AMOUNT_MODULUS = 10 ** 9 ", "AMOUNT_MODULUS = 10 ** 12"),
    "threshold": ("FEE_LIMIT_INCLUSIVE = True", "FEE_LIMIT_INCLUSIVE = False"),
}
FILESUM_BUGS = {
    "banker": ("ROUNDING = ROUND_AWAY", "ROUNDING = ROUND_EVEN"),
    "no_truncation": ("NAME_WIDTH = 8 ", "NAME_WIDTH = 10"),
    "threshold": ("LIMIT_EXCLUSIVE = True", "LIMIT_EXCLUSIVE = False"),
}


@pytest.fixture(scope="session")
def cache_dir(tmp_path_factory):
    """One compile cache for the whole test session (keeps cobc/javac runs few)."""
    return str(tmp_path_factory.mktemp("difftest-cache"))


@pytest.fixture(scope="session", autouse=True)
def _isolated_cache_env(cache_dir):
    old = os.environ.get("TORIDE_CACHE_DIR")
    os.environ["TORIDE_CACHE_DIR"] = cache_dir
    yield
    if old is None:
        os.environ.pop("TORIDE_CACHE_DIR", None)
    else:
        os.environ["TORIDE_CACHE_DIR"] = old
