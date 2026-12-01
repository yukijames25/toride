"""Helpers for the mutation tests: fixtures, inputs and a cached runner."""
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from toride.migrate.cobol import parse_file  # noqa: E402
from toride.migrate.difftest import CobolTarget, JavaTarget, PythonTarget, TestCase, compare  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = os.path.join(HERE, "programs")
DEV = os.path.join(ROOT, "eval", "corpus", "dev")
HAVE_COBC = shutil.which("cobc") is not None
HAVE_JAVA = shutil.which("javac") is not None and shutil.which("java") is not None
try:
    from toride.migrate.backends.python import gen as _pygen  # noqa: F401
    HAVE_PYGEN = True
except Exception:  # the Python back end is optional here
    HAVE_PYGEN = False

SJIS = "あいうえお".encode("cp932")
# hand-picked inputs: each makes at least one mutant of the operators below visible
INPUTS = {
    "mutnum": [b"10032000\n", b"00490010\n", b"10020005\n", b"00050011\n"],
    "mutstr": [b"ABCD EFG,A,,X\n", b"A BCDEFGH,,Q\n", b"A" + SJIS + b",Z\n"],
    "mutfile": [b"ABCDEFGHIJ\n", b"AB\n", b"A" + SJIS + b"\n"],
}
# operator -> fixture whose inputs must reveal it
OPERATOR_FIXTURE = {
    "ROUND-DROP": "mutnum", "ROUND-ADD": "mutnum", "SIZEERR-DROP": "mutnum", "SIZEERR-ADD": "mutnum",
    "PIC-WIDEN": "mutnum", "PIC-NARROW": "mutnum", "PIC-SCALE": "mutnum", "SIGN-DROP": "mutnum",
    "SIGN-ADD": "mutnum", "EDIT-PIC": "mutnum", "INIT-VALUE": "mutnum", "REL-BOUNDARY": "mutnum",
    "THRU-BOUND": "mutnum", "CONST-NUDGE": "mutnum", "ARITH-ORDER": "mutnum", "LOOP-BOUND": "mutnum",
    "ALNUM-LEN": "mutstr", "JUST-FLIP": "mutstr", "MOVE-TRUNC": "mutstr", "REFMOD-SHIFT": "mutstr",
    "STR-DELIM": "mutstr",
}
RT_FIXTURE = {"RT-BANKERS": "mutnum", "RT-NOSTRIP": "mutfile", "RT-CHARTRUNC": "mutstr"}


def source(name):
    return os.path.join(PROGRAMS, name + ".cob")


def cases(name):
    return [TestCase(id="%s-%d" % (name, i), stdin=data) for i, data in enumerate(INPUTS[name])]


_REF = {}
_PROG = {}


def program(name):
    if name not in _PROG:
        _PROG[name] = parse_file(source(name))
    return _PROG[name]


def reference(name):
    """Observations of the cobc-built original for the fixture's inputs (cached)."""
    if name not in _REF:
        with CobolTarget(source(name)) as ref:
            _REF[name] = [ref.run(c) for c in cases(name)]
        for o in _REF[name]:
            assert o.error is None and not o.timed_out, o
    return _REF[name]


def run_candidate(path, lang, test_cases):
    cls = PythonTarget if lang == "python" else JavaTarget
    with cls(path) as cand:
        return [cand.run(c) for c in test_cases]


def differing(name, path, lang):
    """Number of fixture inputs on which the program at ``path`` differs from cobc."""
    obs = run_candidate(path, lang, cases(name))
    return sum(1 for a, b in zip(reference(name), obs) if compare(a, b))
