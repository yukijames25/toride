"""RT- mutants: whole-program run-time semantics mistakes (Python target only).

They model a wrong *library* rather than a wrong statement.  Nothing in the
back end or the runtime is changed: the program is generated normally and a
patch is appended to the *copy* of ``toride_rt.py`` that the back end puts next
to the generated module.  The patch rebinds a runtime function at the end of
the module, so both the generated code (``rt.store(...)``) and the runtime's own
internal callers see the mutated version.
"""
from __future__ import annotations

import os

from toride.migrate.cobol import ir

from .operators import ARITH, statements

# id -> (en, ja, applicable(program), patch source)
_BANKERS = '''
_toride_orig_store = store


def store(f, d, rounded=False, keep=False):
    # mutant: ROUNDED uses round-half-to-even (banker's rounding, Python's round())
    if rounded and d.s is not None and d.s > f.scale:
        diff = d.s - f.scale
        q, r = divmod(abs(d.v), p10(diff))
        half = 5 * p10(diff - 1)
        if r > half or (r == half and q % 2 == 1):
            q += 1
        return _toride_orig_store(f, Dec(-q if d.v < 0 else q, f.scale), False, keep)
    return _toride_orig_store(f, d, rounded, keep)
'''

_NOSTRIP = '''
def _toride_write_nostrip(self, rec):
    # mutant: LINE SEQUENTIAL WRITE keeps the trailing spaces of the record
    if self.fh is None or self.mode not in ("OUTPUT", "EXTEND"):
        return self._done(b"48")
    data = bytes(rec.buf[rec.off:rec.off + rec.len])
    try:
        self.fh.write(data + b"\\n")
    except OSError:
        return self._done(b"30")
    return self._done(b"00")


LineFile.write = _toride_write_nostrip
'''

_CHARTRUNC = '''
_toride_orig_put_alnum = _put_alnum


def _put_alnum(f, data):
    # mutant: truncation counts cp932 characters, so a double-byte character is
    # never split - the half that COBOL keeps becomes a space
    n = f.len
    if len(data) > n and not f.just:
        i = 0
        while i < n:
            c = data[i]
            w = 2 if (0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC) else 1
            if i + w > n:
                break
            i += w
        data = bytes(data[:i]) + b" " * (n - i)
    _toride_orig_put_alnum(f, data)
'''


def _has_rounded(p):
    return any(isinstance(s, ARITH) and any(t.rounded for t in s.targets) for _l, _i, s in statements(p))


def _has_write(p):
    return any(isinstance(s, ir.Write) for _l, _i, s in statements(p))


def _has_alnum_move(p):
    for _l, _i, s in statements(p):
        if isinstance(s, ir.Move) and not isinstance(s.source, (ir.Figurative, ir.NumLit)):
            for t in s.targets:
                if p.items[t.item].category in ("alphanumeric", "group", "alphabetic") or t.refmod_start is not None:
                    return True
    return False


RT_OPERATORS = [
    ("RT-BANKERS", "library rounds half to even (banker's rounding) instead of half away from zero",
     "実行時ライブラリの四捨五入が銀行丸め（偶数丸め）になっている", _has_rounded, _BANKERS),
    ("RT-NOSTRIP", "LINE SEQUENTIAL WRITE does not strip trailing spaces",
     "LINE SEQUENTIAL の WRITE が末尾の空白を落とさない", _has_write, _NOSTRIP),
    ("RT-CHARTRUNC", "PIC X truncation by cp932 character instead of by byte",
     "PIC X の切り捨てをバイトではなく文字（cp932）単位で行う", _has_alnum_move, _CHARTRUNC),
]
RT_IDS = [o[0] for o in RT_OPERATORS]


def applicable(program):
    """[(mutant id, operator, description)] of the RT- mutants that make sense for ``program``."""
    return [("%s@L0#0" % op, op, en) for op, en, _ja, pred, _patch in RT_OPERATORS if pred(program)]


def patch_runtime(out_dir: str, operator: str) -> None:
    path = os.path.join(out_dir, "toride_rt.py")
    for op, _en, _ja, _pred, patch in RT_OPERATORS:
        if op == operator:
            with open(path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write("\n\n# ---- toride.migrate.mutation: %s ----\n" % op)
                fh.write(patch)
            with open(path, "r", encoding="utf-8") as fh:
                compile(fh.read(), path, "exec")
            return
    raise KeyError(operator)
