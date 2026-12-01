# SPDX-License-Identifier: MIT
# Copyright (c) 2026 toride contributors
"""toride_rt - run-time library for COBOL programs translated to Python by toride.

Clean-room implementation (see docs/CLEANROOM_SPEC.md): written from the COBOL
standard, the GnuCOBOL user documentation and observations of programs built
with cobc 3.1.2 (stdout / exit code / files of small probe programs).  It does
not contain or derive from GnuCOBOL / libcob source code.

The generated module keeps COBOL storage as ``bytearray`` records and describes
each data item by a ``Field`` (buffer, offset, length, category, picture
attributes).  All semantics of the COBOL statements live here.
"""
from __future__ import annotations

import os
import sys

__all__ = ["Field", "Dec", "Runtime", "StopRun", "Abort"]

RT_VERSION = "0.1.0"


# --------------------------------------------------------------------------- control flow

class StopRun(Exception):
    """STOP RUN / GOBACK.  ``code`` None means: use RETURN-CODE."""

    def __init__(self, code=None):
        Exception.__init__(self, code)
        self.code = code


class Abort(Exception):
    """The run-time system ends the program (as the cobc-built program would)."""

    def __init__(self, code, message=""):
        Exception.__init__(self, code, message)
        self.code = code
        self.message = message


class NextSentence(Exception):
    pass


# set by an operation that raises the size error condition by itself (0 ** 0)
EXC = [False]


def exit_code(n):
    """Process exit status for a RETURN-CODE value (the low 8 bits, like a C exit())."""
    try:
        n = int(n)
    except Exception:
        n = 0
    return n & 0xFF


# --------------------------------------------------------------------------- decimal numbers

_P10 = [10 ** i for i in range(80)]


def p10(n):
    return _P10[n] if 0 <= n < 80 else 10 ** n


def _tdiv(a, b):
    """Integer division truncated toward zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


class Dec(object):
    """Exact decimal: value = v / 10**s.  s None = not a number (division by zero)."""
    __slots__ = ("v", "s")

    def __init__(self, v, s=0):
        self.v = v
        self.s = s

    def __repr__(self):
        return "Dec(%r, %r)" % (self.v, self.s)

    def _al(self, o):
        if self.s >= o.s:
            return self.v, o.v * p10(self.s - o.s), self.s
        return self.v * p10(o.s - self.s), o.v, o.s

    def __add__(self, o):
        if self.s is None or o.s is None:
            return NAN
        a, b, s = self._al(o)
        return Dec(a + b, s)

    def __sub__(self, o):
        if self.s is None or o.s is None:
            return NAN
        a, b, s = self._al(o)
        return Dec(a - b, s)

    def __mul__(self, o):
        if self.s is None or o.s is None:
            return NAN
        return Dec(self.v * o.v, self.s + o.s)

    def __truediv__(self, o):
        if self.s is None or o.s is None or o.v == 0:
            return NAN
        # observed with cobc: the quotient keeps 38 more decimal places than the
        # dividend has beyond the divisor (truncated)
        extra = 38 + max(0, o.s - self.s)
        q = _tdiv(self.v * p10(extra), o.v)
        return Dec(q, self.s + extra - o.s)

    def __pow__(self, o):
        if self.s is None or o.s is None:
            return NAN
        e = _tdiv(o.v, p10(o.s))
        if e == 0:
            if self.v == 0:
                EXC[0] = True
            return Dec(1, 0)
        if e > 0:
            return Dec(self.v ** e, self.s * e)
        if self.v == 0:
            return Dec(0, 0)
        return D1 / Dec(self.v ** (-e), self.s * (-e))

    def __neg__(self):
        if self.s is None:
            return NAN
        return Dec(-self.v, self.s)

    def int(self):
        if self.s is None:
            return 0
        return _tdiv(self.v, p10(self.s)) if self.s > 0 else self.v * p10(-self.s)

    def sign(self):
        if self.s is None or self.v == 0:
            return 0
        return 1 if self.v > 0 else -1


D0 = Dec(0, 0)
D1 = Dec(1, 0)
NAN = Dec(0, None)


def dint(n):
    return Dec(int(n), 0)


def dcmp(a, b):
    if a.s is None or b.s is None:
        return 0
    x, y, _s = a._al(b)
    return (x > y) - (x < y)


def ncmp(a, b):
    return dcmp(a, b)


# --------------------------------------------------------------------------- figurative constants

class Fig(object):
    """A figurative constant: ``pat`` repeated to the needed length."""
    __slots__ = ("pat", "name")

    def __init__(self, pat, name):
        self.pat = pat
        self.name = name

    def fill(self, n):
        p = self.pat
        return (p * (n // len(p) + 1))[:n]


ZERO = Fig(b"0", "ZERO")
SPACE = Fig(b" ", "SPACE")
HIGH = Fig(b"\xff", "HIGH-VALUE")
LOW = Fig(b"\x00", "LOW-VALUE")
QUOTE = Fig(b'"', "QUOTE")


# --------------------------------------------------------------------------- fields

class Field(object):
    """A view of ``len`` bytes of ``buf`` at ``off`` with COBOL attributes.

    cat: G group, X alphanumeric, A alphabetic, N numeric, E numeric-edited,
         Z alphanumeric-edited.  usage (numeric): D display, B binary (COMP),
         P packed (COMP-3).  sl/ss: SIGN LEADING / SEPARATE.
    """
    __slots__ = ("buf", "off", "len", "cat", "digits", "scale", "signed", "usage", "sl", "ss",
                 "pic", "just", "bwz", "all_lit", "lim", "runs")

    def __init__(self, buf, off, length, cat="X", digits=0, scale=0, signed=False, usage="D",
                 sl=False, ss=False, pic=None, just=False, bwz=False):
        self.buf = buf
        self.off = off
        self.len = length
        self.cat = cat
        self.digits = digits
        self.scale = scale
        self.signed = signed
        self.usage = usage
        self.sl = sl
        self.ss = ss
        self.pic = pic
        self.just = just
        self.bwz = bwz
        self.all_lit = False
        self.lim = None
        self.runs = None

    def _copy(self, off, length):
        f = Field.__new__(Field)
        f.buf = self.buf
        f.off = off
        f.len = length
        f.cat = self.cat
        f.digits = self.digits
        f.scale = self.scale
        f.signed = self.signed
        f.usage = self.usage
        f.sl = self.sl
        f.ss = self.ss
        f.pic = self.pic
        f.just = self.just
        f.bwz = self.bwz
        f.all_lit = self.all_lit
        f.lim = self.lim
        f.runs = self.runs
        return f

    def at(self, delta):
        """The same item ``delta`` bytes further on (table element)."""
        if not delta:
            return self
        return self._copy(self.off + delta, self.len)

    def bytes(self):
        return bytes(self.buf[self.off:self.off + self.len])

    def set(self, data):
        """Store raw bytes (exactly ``len`` of them)."""
        self.buf[self.off:self.off + self.len] = data

    def dec(self):
        return get_dec(self)

    def int(self):
        return _disp_int(self)


class NumLit(Field):
    """A numeric literal: a DISPLAY field holding its digits plus the exact value."""
    __slots__ = ("d", "text")

    def dec(self):
        return self.d

    def int(self):
        return self.d.int()


def numlit(text):
    t = text.strip()
    neg = t.startswith("-")
    body = t.lstrip("+-")
    ip, _dot, fp = body.partition(".")
    digits = (ip + fp) or "0"
    f = NumLit(bytearray(digits.encode("ascii")), 0, len(digits), "N", len(digits), len(fp),
               t[:1] in "+-", "D")
    v = int(digits)
    f.d = Dec(-v if neg else v, len(fp))
    f.text = t.encode("ascii")
    f.lim = neg
    return f


def strlit(data):
    if isinstance(data, str):
        data = data.encode("latin-1")
    return Field(bytearray(data), 0, len(data), "X")


def alnum(data):
    return strlit(data)


def all_lit(data):
    if isinstance(data, str):
        data = data.encode("latin-1")
    f = Field(bytearray(data), 0, len(data), "X")
    f.all_lit = True
    return f


def intfield(n):
    """An index value used as an operand (shown like a signed 9-digit binary item)."""
    buf = bytearray(4)
    f = Field(buf, 0, 4, "N", 9, 0, True, "B")
    _store_value(f, int(n))
    return f


def refmod(f, start, length=None):
    """Reference modification f(start:length): an alphanumeric view."""
    if length is None:
        length = f.len - start + 1
    g = Field(f.buf, f.off + start - 1, length, "X")
    return g


# --------------------------------------------------------------------------- numeric storage: decoding

def _is_num(f):
    return f.cat == "N"


def _sign_pos(f):
    """Index (in the field) of the byte that carries an embedded (overpunched) sign, or -1."""
    if not f.signed or f.ss or f.usage != "D":
        return -1
    return 0 if f.sl else f.len - 1


def _unpunch(c):
    """Embedded sign byte -> (digit byte, negative, changed)."""
    if 0x30 <= c <= 0x39:
        return c, False, False
    if 0x70 <= c <= 0x79:
        return c - 0x40, True, False
    if c == 0x20:
        return c, False, False
    return 0x30, False, True


def _disp_digits(f, fix=False):
    """DISPLAY numeric item -> (negative, [digit codes]) where a digit code is byte - '0'
    (not validated: garbage stays garbage).  With ``fix`` an invalid embedded sign byte is
    rewritten as the run-time does when it reads the item."""
    b = f.buf
    o = f.off
    n = f.len
    neg = False
    if f.signed and f.ss:
        k = o if f.sl else o + n - 1
        neg = b[k] == 0x2D
        if fix and not neg:
            b[k] = 0x2B
        raw = b[o + 1:o + n] if f.sl else b[o:o + n - 1]
        return neg, [c - 0x30 for c in raw]
    raw = list(b[o:o + n])
    if f.signed:
        k = 0 if f.sl else n - 1
        c, neg, changed = _unpunch(raw[k])
        raw[k] = c
        if changed and fix:
            b[o + k] = c
    return neg, [c - 0x30 for c in raw]


def _pack_digits(f):
    """COMP-3 item -> (negative, [nibbles])."""
    b = f.buf[f.off:f.off + f.len]
    nib = []
    for c in b:
        nib.append(c >> 4)
        nib.append(c & 15)
    sign = nib.pop()
    if len(nib) > f.digits:
        nib = nib[len(nib) - f.digits:]
    return sign == 0x0D, nib


def _bin_value(f):
    return int.from_bytes(bytes(f.buf[f.off:f.off + f.len]), "big", signed=f.signed)


def _digits_value(digs):
    v = 0
    for d in digs:
        v = v * 10 + d
    return v


def get_dec(f):
    """Numeric value of an operand as a Dec."""
    if isinstance(f, NumLit):
        return f.d
    if isinstance(f, Fig):
        return D0
    c = f.cat
    if c == "N":
        u = f.usage
        if u == "D":
            return _disp_dec(f)
        if u == "B":
            return Dec(_bin_value(f), f.scale)
        neg, nib = _pack_digits(f)
        v = _digits_value(nib)
        return Dec(-v if (neg and f.signed) else v, f.scale)
    if c == "E":
        return _deedit(f)
    # alphanumeric used as a number
    return _alnum_to_dec(f.bytes(), f.len, 0, False)


def _disp_dec(f):
    """Value of a DISPLAY numeric item for arithmetic and comparisons.

    Observed with cobc for invalid digit bytes: leading bytes whose low half-byte is zero
    (space, '0', 'p', ...) count as leading zeros (the last position excepted); a first
    significant byte NUL gives -10**n and 0xFF gives 10**n (n = digit positions); any other
    byte counts as (byte - '0') and a negative total wraps around modulo 2**64."""
    neg, digs = _disp_digits(f, False)
    n = len(digs)
    k = 0
    while k < n:
        c = digs[k]
        if c == -48:
            return Dec(-p10(n), f.scale)
        if c == 0xCF:
            return Dec(p10(n), f.scale)
        if k < n - 1 and ((c + 0x30) & 0x0F) == 0:
            k += 1
            continue
        break
    v = 0
    for d in digs[k:]:
        v = v * 10 + d
    if v < 0 and n <= 18:
        v &= (1 << 64) - 1
    if f.signed:
        _disp_digits(f, True)
    return Dec(-v if neg else v, f.scale)


def _disp_int(f):
    """Integer value as read for subscripts and integer comparisons: every byte counts as
    (byte - '0'), no wrap-around (observed with cobc)."""
    if f.cat != "N" or f.usage != "D":
        return get_dec(f).int()
    neg, digs = _disp_digits(f, False)
    v = 0
    for d in digs:
        v = v * 10 + d
    if neg:
        v = -v
    s = f.scale
    return _tdiv(v, p10(s)) if s > 0 else v


def _alnum_to_dec(data, nint, nfrac, strict):
    r = _parse_alnum_number(data, nint, nfrac, strict)
    if r is None:
        return Dec(0, nfrac)
    neg, ints, fr = r
    v = int((ints or b"0") + fr.ljust(nfrac, b"0") if nfrac else (ints or b"0"))
    return Dec(-v if neg else v, nfrac)


_DIG = frozenset(b"0123456789")
_SPC = frozenset(b" ,")


def _parse_alnum_number(s, nint, nfrac, strict):
    """Alphanumeric data moved to a numeric item with ``nint`` integer and ``nfrac``
    fraction digits.  Returns (negative, integer digits, fraction digits) or None when the
    data is not accepted (the item then receives zero).

    Observed rules (cobc 3.1.2): leading spaces and one sign may precede the number; spaces
    and commas inside it are ignored; the first '.' is the decimal point.  For COMP and
    COMP-3 items (``strict``) every other character makes the data invalid.  For DISPLAY
    items only the positions that reach the receiving item are checked: the integer digits
    kept (plus the character just before them), anything between the last integer digit
    and the point, and the fraction digits kept."""
    n = len(s)
    i = 0
    while i < n and s[i] == 0x20:
        i += 1
    neg = False
    if i < n and s[i] in (0x2B, 0x2D):
        neg = s[i] == 0x2D
        i += 1
    body = s[i:]
    dp = body.find(b".")
    ip = body if dp < 0 else body[:dp]
    fp = b"" if dp < 0 else body[dp + 1:]
    if strict:
        for c in ip:
            if c not in _DIG and c not in _SPC:
                return None
        for c in fp:
            if c not in _DIG and c not in _SPC:
                return None
        ints = bytes(c for c in ip if c in _DIG)
        fr = bytes(c for c in fp if c in _DIG)
        return neg, (ints[-nint:] if nint else b""), fr[:nfrac]
    e = len(ip)
    while e > 0 and ip[e - 1] not in _DIG:
        e -= 1
    got = []
    k = e - 1
    while k >= 0 and len(got) < nint:
        c = ip[k]
        if c in _DIG:
            got.append(c)
        elif c not in _SPC:
            return None
        k -= 1
    if len(got) == nint:
        while k >= 0 and ip[k] in _SPC:
            k -= 1
        if k >= 0 and ip[k] not in _DIG:
            return None
    ints = bytes(reversed(got))
    fr = b""
    if nfrac:
        for c in ip[e:]:
            if c not in _SPC:
                return None
        if dp >= 0:
            got = []
            for c in fp:
                if len(got) >= nfrac:
                    break
                if c in _DIG:
                    got.append(c)
                elif c not in _SPC:
                    return None
            fr = bytes(got)
    return neg, ints, fr


# --------------------------------------------------------------------------- numeric storage: encoding

def _bin_size_ok(f, v):
    return v


def _put_disp_digits(f, neg, digs):
    """Write digit codes (len == digit positions) and the sign into a DISPLAY item."""
    b = f.buf
    o = f.off
    out = bytearray((0x30 + d) & 0xFF for d in digs)
    if f.signed:
        if f.ss:
            sc = 0x2D if neg else 0x2B
            if f.sl:
                out[0:0] = bytes((sc,))
            else:
                out.append(sc)
        elif neg and out:
            k = 0 if f.sl else len(out) - 1
            c = out[k]
            if 0x30 <= c <= 0x39:
                out[k] = c + 0x40
    b[o:o + f.len] = out


def _ndigits(f):
    """Digit positions of a numeric (DISPLAY) item."""
    return f.len - 1 if (f.signed and f.ss) else f.len


def _store_value(f, v, negzero=False):
    """Store integer ``v`` (already scaled to f.scale and reduced to f.digits) into numeric f.
    ``negzero``: a zero that keeps its minus sign (high-order truncation of a negative value)."""
    u = f.usage
    neg = v < 0 or negzero
    if not f.signed:
        neg = False
        v = abs(v)
    if u == "D":
        nd = _ndigits(f)
        s = str(abs(v)).rjust(nd, "0")[-nd:] if nd else ""
        _put_disp_digits(f, neg and (v != 0 or negzero), [ord(c) - 48 for c in s])
    elif u == "B":
        n = f.len
        if f.signed:
            x = v
        else:
            x = abs(v)
        x &= (1 << (8 * n)) - 1
        f.buf[f.off:f.off + n] = x.to_bytes(n, "big")
    else:
        n = f.len
        nd = 2 * n - 1
        s = str(abs(v)).rjust(nd, "0")[-nd:]
        if f.signed:
            sign = 0x0D if (neg and (v != 0 or negzero)) else 0x0C
        else:
            sign = 0x0F
        nib = [ord(c) - 48 for c in s] + [sign]
        f.buf[f.off:f.off + n] = bytes((nib[2 * i] << 4) | nib[2 * i + 1] for i in range(n))


def _scale_to(d, scale, rounded):
    """Integer value of Dec d at ``scale`` (truncated, or rounded half away from zero)."""
    diff = d.s - scale
    if diff <= 0:
        return d.v * p10(-diff)
    q, r = divmod(abs(d.v), p10(diff))
    if rounded and r * 2 >= p10(diff):
        q += 1
    return -q if d.v < 0 else q


def store(f, d, rounded=False, keep=False):
    """Store Dec ``d`` into numeric (or numeric-edited) item f.  Returns True when the size
    error condition is raised.  With ``keep`` (an ON SIZE ERROR phrase is present) the item is
    left unchanged on a size error; otherwise the high-order digits are lost."""
    if d.s is None:
        return True
    if f.cat == "E":
        v = _scale_to(d, _edit_info(f)[2], rounded)
        nd = _edit_info(f)[1] + _edit_info(f)[2]
        if abs(v) >= p10(nd):
            if keep:
                return True
            _edit_store(f, v < 0, abs(v))
            return True
        _edit_store(f, v < 0, abs(v))
        return False
    if f.cat != "N":
        # numeric value into an alphanumeric item (not produced by the back end)
        move(_tmp_num(d), f)
        return False
    v = _scale_to(d, f.scale, rounded)
    lim = p10(f.digits)
    se = abs(v) >= lim
    nz = False
    if se:
        if keep:
            return True
        nz = v < 0
        v = (abs(v) % lim) * (-1 if v < 0 else 1)
    _store_value(f, v, nz)
    return se


def set_int(f, n):
    store(f, Dec(int(n), 0))


def _tmp_num(d):
    """A DISPLAY numeric literal-like field holding Dec d."""
    s = max(d.s, 0)
    v = abs(d.v)
    txt = str(v).rjust(s + 1, "0")
    if s:
        txt = txt[:-s] + "." + txt[-s:]
    return numlit(("-" if d.v < 0 else "") + txt)


def divide_rem(dividend, divisor, q, r, rounded=False, keep=False):
    """DIVIDE ... GIVING q REMAINDER r.  Returns the size error condition."""
    quo = dividend / divisor
    if quo.s is None:
        return True
    se = store(q, quo, rounded, keep)
    if se and keep:
        return True
    qt = Dec(_scale_to(quo, q.scale, False), q.scale)
    rem = dividend - qt * divisor
    se2 = store(r, rem, False, keep)
    return se or se2


# --------------------------------------------------------------------------- numeric editing

def _edit_info(f):
    """Parsed picture of a numeric-edited item, cached in f.runs:
    (symbols, integer digit positions, fraction digit positions)."""
    info = f.runs
    if info is not None:
        return info
    pic = (f.pic or "").upper()
    syms = []
    i = 0
    n = len(pic)
    while i < n:
        c = pic[i]
        if c in "CD" and i + 1 < n and pic[i:i + 2] in ("CR", "DB"):
            syms.append(pic[i:i + 2])
            i += 2
            continue
        if c == "(":
            j = pic.index(")", i)
            cnt = int(pic[i + 1:j])
            syms.extend([syms[-1]] * (cnt - 1))
            i = j + 1
            continue
        syms.append(c)
        i += 1
    # floating insertion: first symbol among $ + - that is repeated
    float_sym = None
    first_float = -1
    for k, c in enumerate(syms):
        if c in "$+-":
            cnt = sum(1 for x in syms if x == c)
            if cnt > 1:
                float_sym = c
                first_float = k
                break
    if first_float > 0 and syms[first_float - 1] in ("$", "+", "-"):
        # observed: a floating string right after another sign / currency symbol ("$--9")
        # uses all its positions for digits
        first_float = -2
    kinds = []      # per symbol: 'd' digit position, 'f' floating digit, 'F' first floating,
    nint = 0        # 'p' point, 'v' implied point, 'i' insertion, 's' sign, 'c' currency
    nfrac = 0
    after = False
    for k, c in enumerate(syms):
        if c in "9Z*":
            kind = "d"
        elif float_sym is not None and c == float_sym:
            kind = "F" if k == first_float else "f"
        elif c == ".":
            kind = "p"
        elif c == "V":
            kind = "v"
        elif c in ",B0/":
            kind = "i"
        elif c in ("+", "-", "CR", "DB"):
            kind = "s"
        elif c == "$":
            kind = "c"
        elif c == "P":
            kind = "P"
        else:
            kind = "i"
        if kind in "pv":
            after = True
        if kind in "df":
            if after:
                nfrac += 1
            else:
                nint += 1
        kinds.append(kind)
    info = (list(zip(syms, kinds)), nint, nfrac, float_sym)
    f.runs = info
    return info


def _edit_store(f, neg, v):
    """Store the non-negative integer v (scaled to the item's fraction digits)."""
    nfrac = _edit_info(f)[2]
    _n, ip, fp = _dec_parts(Dec(v, nfrac))
    _edit_parts(f, neg and v != 0, ip, fp)


def _edit_store_chars(f, neg, chars, pre=False, neg_trail=None):
    data = _edit_bytes(f, neg, chars, pre, neg_trail)
    f.buf[f.off:f.off + f.len] = data[:f.len].ljust(f.len, b" ")


def _edit_bytes(f, neg, chars, pre=False, neg_trail=None):
    """Edit digit characters ``chars`` (integer + fraction positions) by the picture of f.

    ``pre``: significance has already started (a non-zero digit was cut off on the left;
    only happens for invalid data, observed with cobc).  Rules (standard COBOL editing as
    observed with cobc): a zero is suppressed until the first non-zero character, a '9'
    position or the decimal point; any non-'0' character (also a space) is significant; a
    floating insertion symbol goes to the last blank position of the integer part."""
    syms, nint, nfrac, float_sym = _edit_info(f)
    allzero = not chars.strip(b"0")
    if neg_trail is None:
        neg_trail = neg
    if f.bwz and allzero and not pre:
        return b" " * f.len
    has_star = False
    has_nine = False
    for c, k in syms:
        if c == "*":
            has_star = True
        elif c == "9":
            has_nine = True
    if allzero and not pre and not has_nine:
        if has_star:
            return bytes(0x2E if k == "p" else 0x2A for c, k in syms for _ in range(len(c)))
        return b" " * f.len
    fill = 0x2A if has_star else 0x20
    out = []
    di = 0
    started = pre
    int_part = True
    last_blank = -1
    float_done = float_sym is None
    for c, k in syms:
        if k == "d" or k == "f":
            ch = chars[di]
            di += 1
            if not started and ch == 0x30 and c != "9":
                out.append(0x2A if c == "*" else 0x20)
                if int_part and c != "*":
                    last_blank = len(out) - 1
            else:
                started = True
                if ch == 0x20 and int_part:
                    last_blank = len(out)
                out.append(0x20 if ch == 0x42 else ch)
        elif k == "F":
            out.append(0x20)
            last_blank = len(out) - 1
        elif k == "p" or k == "v":
            if not float_done:
                _put_float(out, last_blank, float_sym, neg)
                float_done = True
            int_part = False
            started = True
            if k == "p":
                out.append(0x2E)
        elif k == "i":
            ch = {"B": 0x20, "0": 0x30, "/": 0x2F, ",": 0x2C}.get(c, ord(c[0]))
            if started or c in ("0", "/"):
                out.append(ch)
            else:
                out.append(fill)
                if int_part and fill == 0x20:
                    last_blank = len(out) - 1
        elif k == "s":
            ng = neg_trail if out else neg
            if c == "+":
                out.append(0x2D if ng else 0x2B)
            elif c == "-":
                out.append(0x2D if ng else 0x20)
            elif c == "CR":
                out.extend(b"CR" if neg else b"  ")
            else:
                out.extend(b"DB" if neg else b"  ")
        elif k == "c":
            out.append(0x24)
    if not float_done:
        _put_float(out, last_blank, float_sym, neg)
    return bytes(out)


def _put_float(out, pos, sym, neg):
    ch = {"$": 0x24, "+": 0x2D if neg else 0x2B, "-": 0x2D if neg else 0x20}[sym]
    if pos >= 0:
        out[pos] = ch


def _deedit(f):
    """Value of a numeric-edited item (de-editing).  Observed with cobc: every digit
    character of the item counts (also an inserted '0'), the scale is the number of digit
    positions after the decimal point, and '-' or 'CR' make the value negative ('DB' does not)."""
    syms, nint, nfrac, float_sym = _edit_info(f)
    b = bytes(f.buf[f.off:f.off + f.len])
    digs = [c - 0x30 for c in b if 0x30 <= c <= 0x39]
    neg = (b"-" in b) or (b"CR" in b)
    v = _digits_value(digs)
    return Dec(-v if neg else v, nfrac)


# --------------------------------------------------------------------------- MOVE

def _num_repr(f):
    """Numeric source -> (negative, integer digit codes, fraction digit codes)."""
    if isinstance(f, NumLit):
        neg = f.d.v < 0
        t = f.text.lstrip(b"+-")
        ip, _dot, fp = t.partition(b".")
        return neg, [c - 48 for c in ip], [c - 48 for c in fp]
    u = f.usage
    if u == "D":
        neg, digs = _disp_digits(f, True)
    elif u == "P":
        neg, digs = _pack_digits(f)
        neg = neg and f.signed
    else:
        v = _bin_value(f)
        neg = v < 0
        digs = [ord(c) - 48 for c in str(abs(v)).rjust(f.digits, "0")]
    s = f.scale
    if s >= 0:
        ni = len(digs) - s
        if ni < 0:
            return neg, [], [0] * (-ni) + digs
        return neg, digs[:ni], digs[ni:]
    return neg, digs + [0] * (-s), []


def _align(ip, fp, nint, nfrac):
    ip2 = ([0] * (nint - len(ip)) + ip)[-nint:] if nint > 0 else []
    fp2 = (fp + [0] * nfrac)[:nfrac] if nfrac > 0 else []
    return ip2 + fp2


def _num_to_num(src, dst):
    """Numeric to numeric MOVE.  Digits move one by one (aligned on the decimal point), so
    invalid digit bytes travel as they are; observed: a space or NUL becomes '0' in a DISPLAY
    receiving item, a COMP-3 receiving item packs (byte - '0') pairwise without masking, and a
    COMP item takes the value accumulated modulo 2**64 and reduced to its digits."""
    neg, ip, fp = _num_repr(src)
    nint = dst.digits - dst.scale
    nfrac = dst.scale
    if not dst.signed:
        neg = False
    elif neg and dst.usage == "P" and src.usage == "P" and not any(_align(ip, fp, nint, nfrac)):
        neg = False         # COMP-3 to COMP-3: a zero result is positive
    if dst.usage == "D":
        digs = _align(ip, fp, nint, nfrac)
        nd = _ndigits(dst)
        digs = ([0] * (nd - len(digs)) + digs)[-nd:] if nd else []
        digs = [0 if d in (-48, -16) else d for d in digs]
        _put_disp_digits(dst, neg, digs)
        return
    if dst.usage == "P":
        n = dst.len
        nd = 2 * n - 1
        digs = _align(ip, fp, nint, nfrac)
        digs = ([0] * (nd - len(digs)) + digs)[-nd:]
        if dst.signed:
            sign = 0x0D if neg else 0x0C
        else:
            sign = 0x0F
        nib = [0 if d == -16 else d & 0xFF for d in digs] + [sign]
        dst.buf[dst.off:dst.off + n] = bytes(((nib[2 * i] << 4) | nib[2 * i + 1]) & 0xFF for i in range(n))
        return
    # binary destination: through the value
    v = _scale_to(Dec(_digits_value(ip + fp), len(fp)), dst.scale, False)
    if v < 0:
        v &= (1 << 64) - 1
    v %= p10(dst.digits)
    _store_value(dst, -v if neg else v)


def _num_to_edit(src, dst):
    """Numeric to numeric-edited MOVE (digit characters move as they are)."""
    neg, ip, fp = _num_repr(src)
    _edit_parts(dst, neg, ip, fp)


def _edit_parts(dst, neg, ip, fp):
    """Edit a number given as sign + integer / fraction digit codes into dst."""
    syms, nint, nfrac, _fs = _edit_info(dst)
    digs = _align(ip, fp, nint, nfrac)
    # observed: a leading sign or CR/DB shows '-' only for a non-zero edited value, a trailing
    # '+' / '-' already when the next (cut-off) decimal digit of the source is not zero
    pre = False
    if syms and syms[0][0] in ("+", "-", "$"):
        # observed: a sign or currency symbol in the first position takes the next digit on
        # the left (cut off); it is never shown, but a non-zero digit there starts
        # significance, prevents BLANK WHEN ZERO and makes the value count as non-zero
        ipf = [0] * (nint + 1 - len(ip)) + ip
        pre = ipf[len(ipf) - nint - 1] != 0
    neg_trail = neg and (pre or any(_align(ip, fp, nint, nfrac + 1)))
    neg = neg and (pre or any(digs))
    _edit_store_chars(dst, neg, bytes((0x30 + d) & 0xFF for d in digs), pre, neg_trail)


def _dec_parts(d):
    """Dec -> (negative, integer digits, fraction digits)."""
    s = max(d.s, 0)
    t = str(abs(d.v) * (p10(-d.s) if d.s < 0 else 1)).rjust(s + 1, "0")
    ip, fp = t[:len(t) - s], t[len(t) - s:]
    return d.v < 0, [ord(c) - 48 for c in ip], [ord(c) - 48 for c in fp]


def _put_alnum(f, data):
    """Alphanumeric MOVE of ``data`` into f (padding with spaces, JUSTIFIED RIGHT honoured)."""
    n = f.len
    m = len(data)
    if f.just:
        if m >= n:
            f.buf[f.off:f.off + n] = data[m - n:]
        else:
            f.buf[f.off:f.off + n] = b" " * (n - m) + bytes(data)
    else:
        if m >= n:
            f.buf[f.off:f.off + n] = data[:n]
        else:
            f.buf[f.off:f.off + n] = bytes(data) + b" " * (n - m)


def _alnum_edit(f, data):
    """MOVE into an alphanumeric-edited item: data characters go to X/A/9 positions."""
    pic = _expand_pic(f.pic or "")
    out = bytearray()
    k = 0
    for c in pic:
        if c in "XA9":
            out.append(data[k] if k < len(data) else 0x20)
            k += 1
        elif c == "B":
            out.append(0x20)
        elif c == "0":
            out.append(0x30)
        elif c == "/":
            out.append(0x2F)
        else:
            out.append(ord(c))
    f.buf[f.off:f.off + f.len] = bytes(out[:f.len]).ljust(f.len, b" ")


def _expand_pic(pic):
    out = []
    i = 0
    while i < len(pic):
        c = pic[i]
        if c == "(":
            j = pic.index(")", i)
            out.append(out[-1] * (int(pic[i + 1:j]) - 1))
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _alnum_view(src):
    """Bytes of a source operand as an alphanumeric sending item."""
    if isinstance(src, NumLit):
        t = src.text.lstrip(b"+-")
        return t.replace(b".", b"")
    if src.cat == "N":
        if src.usage == "D":
            neg, digs = _disp_digits(src, True)
            return bytes((0x30 + d) & 0xFF for d in digs)
        neg, ip, fp = _num_repr(src)
        return bytes((0x30 + d) & 0xFF for d in ip + fp)
    return src.bytes()


def move(src, dst):
    """MOVE src TO dst."""
    dc = dst.cat
    if isinstance(src, Fig):
        _move_fig(src, dst)
        return
    if src.all_lit:
        _move_all(src.bytes(), dst)
        return
    sc = src.cat
    if sc == "G" or dc == "G":
        # group moves are alphanumeric moves of the bytes, without conversion
        _put_alnum(dst, _alnum_view(src) if isinstance(src, NumLit) else src.bytes())
        return
    if dc in "XA":
        _put_alnum(dst, _alnum_view(src) if sc == "N" else src.bytes())
        return
    if dc == "Z":
        _alnum_edit(dst, _alnum_view(src) if sc == "N" else src.bytes())
        return
    if dc == "N":
        if sc == "N":
            _num_to_num(src, dst)
        elif sc == "E":
            _num_to_num(_tmp_num(_deedit(src)), dst)
        else:
            _alnum_to_num(src.bytes(), dst)
        return
    if dc == "E":
        if sc == "N":
            _num_to_edit(src, dst)
        elif sc == "E":
            _num_to_edit(_tmp_num(_deedit(src)), dst)
        else:
            info = _edit_info(dst)
            r = _parse_alnum_number(src.bytes(), info[1] + 1, info[2] + 1, True)
            if r is None:
                _edit_parts(dst, False, [], [])
            else:
                neg, ints, fr = r
                _edit_parts(dst, neg, [c - 48 for c in ints], [c - 48 for c in fr])
        return
    _put_alnum(dst, src.bytes())


def _alnum_to_num(data, dst):
    strict = dst.usage != "D"
    nint = dst.digits - dst.scale
    nfrac = dst.scale
    r = _parse_alnum_number(bytes(data), max(nint, 0), max(nfrac, 0), strict)
    if r is None:
        neg, ints, fr = False, b"", b""
    else:
        neg, ints, fr = r
    v = int((ints or b"0") + fr.ljust(nfrac, b"0")) if nfrac > 0 else int(ints or b"0")
    if not dst.signed:
        neg = False
    v = v % p10(dst.digits)
    _store_value(dst, -v if neg else v, neg and v == 0)


def _move_fig(fig, dst):
    dc = dst.cat
    if fig is ZERO:
        if dc == "N":
            _store_value(dst, 0)
            return
        if dc == "E":
            _edit_store(dst, False, 0)
            return
    if dc == "Z":
        _alnum_edit(dst, fig.fill(dst.len))
        return
    if dc == "E" and fig is not SPACE:
        _edit_store(dst, False, 0)      # observed: edited like zero
        return
    dst.buf[dst.off:dst.off + dst.len] = fig.fill(dst.len)


def _move_all(pat, dst):
    data = (pat * (dst.len // max(len(pat), 1) + 1))[:dst.len]
    if dst.cat == "N" and dst.usage == "B":
        if not pat.strip(b" "):
            dst.buf[dst.off:dst.off + dst.len] = data
            return
        # observed: the literal is read as 38 digits (byte - '0'), modulo 2**64
        v = 0
        for i in range(38):
            v = (v * 10 + pat[i % len(pat)] - 0x30) & ((1 << 64) - 1)
        v = ((v * p10(dst.scale)) & ((1 << 64) - 1)) % p10(dst.digits)
        _store_value(dst, v)
        return
    if dst.cat == "N" and dst.usage == "P":
        _alnum_to_num((pat * (dst.digits + 1))[:dst.digits], dst)
        return
    if dst.cat == "N":
        _alnum_to_num(data, dst)
        return
    if dst.cat == "E":
        move(strlit(data), dst)
        return
    dst.buf[dst.off:dst.off + dst.len] = data


def init_item(f):
    """INITIALIZE of an elementary item (numeric -> zero, others -> spaces)."""
    if f.cat in ("N", "E"):
        _move_fig(ZERO, f)
    elif f.cat == "Z":
        _move_fig(SPACE, f)
    else:
        dst = f
        dst.buf[dst.off:dst.off + dst.len] = b" " * dst.len


def initialize(delta, plan):
    """INITIALIZE of a group: ``plan`` is a list of (field, [(count, stride), ...])."""
    for f, dims in plan:
        _init_dims(f, delta, dims)


def _init_dims(f, delta, dims):
    if not dims:
        init_item(f.at(delta))
        return
    (count, stride), rest = dims[0], dims[1:]
    for i in range(count):
        _init_dims(f, delta + i * stride, rest)


def set_value(f, value):
    """Initial VALUE of an item."""
    if isinstance(value, Fig):
        _move_fig(value, f)
        return
    if isinstance(value, NumLit):
        if f.cat == "N":
            store(f, value.d)
        elif f.cat == "E":
            v = _scale_to(value.d, _edit_info(f)[2], False)
            _edit_store(f, v < 0, abs(v))
        else:
            _put_alnum(f, _alnum_view(value))
        return
    if value.all_lit:
        _move_all(value.bytes(), f)
        return
    # alphanumeric literal: stored as is
    _put_alnum(f, value.bytes()) if f.cat != "N" else _alnum_to_num(value.bytes(), f)


# --------------------------------------------------------------------------- comparisons

def _cmp_bytes(a, b):
    """Compare two byte strings, the shorter one padded with spaces."""
    la, lb = len(a), len(b)
    if la < lb:
        a = a + b" " * (lb - la)
    elif lb < la:
        b = b + b" " * (la - lb)
    return (a > b) - (a < b)


def _cmp_view(x):
    if isinstance(x, NumLit):
        return x.text
    if x.cat == "N":
        return _alnum_view(x)
    return x.bytes()


def acmp(a, b):
    """Alphanumeric comparison (figurative constants and ALL literals repeat)."""
    if isinstance(a, Fig) or (isinstance(a, Field) and a.all_lit):
        return -acmp(b, a)
    # observed: a COMP / COMP-3 item compared with a figurative constant or ALL literal
    # compares its storage bytes; with any other operand its digits
    if (isinstance(b, Fig) or b.all_lit) and not isinstance(a, NumLit) and a.cat == "N" and a.usage != "D":
        x = a.bytes()
    else:
        x = _cmp_view(a)
    if isinstance(b, Fig):
        y = b.fill(len(x))
    elif b.all_lit:
        p = b.bytes()
        y = (p * (len(x) // max(len(p), 1) + 1))[:len(x)]
    else:
        y = _cmp_view(b)
    return _cmp_bytes(x, y)


def cmp_raw(a, b):
    x, y = a.bytes(), b.bytes()
    return (x > y) - (x < y)


def cmp_numdisp(f, n):
    """Integer DISPLAY item compared with an integer.  Observed with cobc: every digit byte
    counts as (byte - '0'), an invalid embedded sign byte counts as '0', and an unsigned
    item is greater than any negative number."""
    n = int(n)
    if not f.signed and n < 0:
        return 1
    if f.signed and not f.ss:
        b = f.buf
        k = f.off if f.sl else f.off + f.len - 1
        c = b[k]
        if c == 0x20:
            saved = c
            b[k] = 0x30
            try:
                v = _disp_int(f)
            finally:
                b[k] = saved
        else:
            v = _disp_int(f)
    else:
        v = _disp_int(f)
    return (v > n) - (v < n)


# --------------------------------------------------------------------------- class conditions

def is_numeric(f):
    x = f
    if isinstance(x, NumLit):
        return True
    if isinstance(x, Fig):
        return x is ZERO
    if x.cat == "N":
        u = x.usage
        if u == "B":
            return True
        if u == "P":
            b = x.buf[x.off:x.off + x.len]
            nib = []
            for c in b:
                nib.append(c >> 4)
                nib.append(c & 15)
            sign = nib.pop()
            if any(d > 9 for d in nib):
                return False
            if x.signed:
                return sign in (0x0C, 0x0D, 0x0F)
            return sign == 0x0F
        b = x.buf[x.off:x.off + x.len]
        if x.signed and x.ss:
            if x.sl:
                s, body = b[0], b[1:]
            else:
                s, body = b[-1], b[:-1]
            return s in (0x2B, 0x2D) and len(body) > 0 and all(0x30 <= c <= 0x39 for c in body)
        if x.signed:
            k = 0 if x.sl else len(b) - 1
            for i, c in enumerate(b):
                if i == k:
                    if not (0x30 <= c <= 0x39 or 0x70 <= c <= 0x79):
                        return False
                elif not 0x30 <= c <= 0x39:
                    return False
            return True
        return all(0x30 <= c <= 0x39 for c in b)
    b = x.bytes()
    return len(b) > 0 and all(0x30 <= c <= 0x39 for c in b)


def _alpha_test(x, ok):
    if isinstance(x, Fig):
        return all(ok(c) for c in x.pat)
    b = x.text if isinstance(x, NumLit) else x.bytes()
    return all(ok(c) for c in b)


def is_alphabetic(x):
    return _alpha_test(x, lambda c: c == 0x20 or 0x41 <= c <= 0x5A or 0x61 <= c <= 0x7A)


def is_alphabetic_upper(x):
    return _alpha_test(x, lambda c: c == 0x20 or 0x41 <= c <= 0x5A)


def is_alphabetic_lower(x):
    return _alpha_test(x, lambda c: c == 0x20 or 0x61 <= c <= 0x7A)


# --------------------------------------------------------------------------- DISPLAY

_FRAC_KEEP = frozenset(b"0123456789+,-/")


def display_bytes(x):
    """Bytes DISPLAY writes for one operand.

    Numeric items are shown with an explicit sign (if signed), a '.' for the scale and the
    digit characters as stored.  Observed with cobc for invalid digit characters: a NUL in the
    integer part is left out, 'B' shows as a space, and in the fraction part any character
    other than a digit, '+', ',', '-', '/' shows as '0'.  A zero value shows a '+' sign."""
    if isinstance(x, Fig):
        return x.pat
    if isinstance(x, NumLit):
        return x.text
    if x.cat != "N":
        return x.bytes()
    u = x.usage
    if u == "D":
        neg, digs = _disp_digits(x, True)
        body = bytes((0x30 + d) & 0xFF for d in digs)
    elif u == "P":
        neg, nib = _pack_digits(x)
        body = bytes(0x30 + d for d in nib)
        neg = neg and x.signed
    else:
        v = _bin_value(x)
        neg = v < 0
        body = str(abs(v)).rjust(x.digits, "0")[-x.digits:].encode("ascii")
    if neg and not body.strip(b"0"):
        neg = False
    s = x.scale
    if s > 0:
        if s > len(body):
            body = b"0" * (s - len(body)) + body
        ip, fp = body[:len(body) - s], body[len(body) - s:]
    else:
        ip, fp = body, b""
    if u != "B":
        ip = ip.replace(b"\x00", b"").replace(b"B", b" ")
        if fp:
            fp = bytes(c if c in _FRAC_KEEP else (0x20 if c == 0x42 else 0x30) for c in fp)
    body = ip + b"." + fp if s > 0 else ip
    if x.signed:
        if x.ss and not x.sl and u == "D":
            return body + (b"-" if neg else b"+")
        body = (b"-" if neg else b"+") + body
    return body


# --------------------------------------------------------------------------- functions

def _text(x):
    if isinstance(x, Fig):
        return x.pat
    if isinstance(x, NumLit):
        return x.text
    if x.cat == "N":
        return display_bytes(x)
    return x.bytes()


def fn_upper(x):
    return strlit(bytes(c - 32 if 0x61 <= c <= 0x7A else c for c in _text(x)))


def fn_lower(x):
    return strlit(bytes(c + 32 if 0x41 <= c <= 0x5A else c for c in _text(x)))


def fn_reverse(x):
    return strlit(_text(x)[::-1])


def fn_trim(x, mode=None):
    b = _text(x)
    if mode == "LEADING":
        t = b.lstrip(b" ")
    elif mode == "TRAILING":
        t = b.rstrip(b" ")
    else:
        t = b.strip(b" ")
    return strlit(t)


def fn_integer(d):
    if d.s is None:
        return NAN
    q, r = divmod(d.v, p10(d.s))       # floor
    return Dec(q, 0)


def fn_integer_part(d):
    return Dec(d.int(), 0)


def fn_abs(d):
    if d.s is None:
        return NAN
    return Dec(abs(d.v), d.s)


def fn_mod(a, b):
    if b.v == 0:
        return D0
    x, y, s = a._al(b)
    return Dec(x - y * (x // y), s)


def fn_rem(a, b):
    if b.v == 0:
        return D0
    x, y, s = a._al(b)
    return Dec(x - y * _tdiv(x, y), s)


def fn_max(*args):
    best = args[0]
    for a in args[1:]:
        if dcmp(a, best) > 0:
            best = a
    return best


def fn_min(*args):
    best = args[0]
    for a in args[1:]:
        if dcmp(a, best) < 0:
            best = a
    return best


def fn_numval(x):
    b = _text(x).strip(b" ")
    neg = False
    if b[:1] in (b"+", b"-"):
        neg = b[:1] == b"-"
        b = b[1:].lstrip(b" ")
    elif b[-1:] in (b"+", b"-"):
        neg = b[-1:] == b"-"
        b = b[:-1].rstrip(b" ")
    elif b[-2:].upper() in (b"CR", b"DB"):
        neg = True
        b = b[:-2].rstrip(b" ")
    ip, _dot, fp = b.partition(b".")
    if not (ip + fp).isdigit() and (ip + fp):
        return D0
    v = int((ip + fp) or b"0")
    return Dec(-v if neg else v, len(fp))


# --------------------------------------------------------------------------- STRING / UNSTRING / INSPECT

def _opbytes(x):
    """Bytes of a STRING / UNSTRING / INSPECT operand (a figurative constant is one character)."""
    if isinstance(x, Fig):
        return x.pat
    if isinstance(x, NumLit):
        return x.text
    if x.cat == "N" and x.usage != "D":
        return _alnum_view(x)
    return x.bytes()


def string_stmt(sources, into, pointer=None):
    """STRING: sources = [(operand, delimiter or None for SIZE)].  Returns overflow."""
    n = into.len
    if pointer is not None:
        p = get_dec(pointer).int()
    else:
        p = 1
    if p < 1 or p > n:
        return True
    buf = into.buf
    base = into.off
    pos = p - 1
    over = False
    for src, delim in sources:
        data = _opbytes(src)
        if delim is not None:
            d = _opbytes(delim)
            k = data.find(d) if d else -1
            if k >= 0:
                data = data[:k]
        for c in data:
            if pos >= n:
                over = True
                break
            buf[base + pos] = c
            pos += 1
        if over:
            break
    if pointer is not None:
        store(pointer, Dec(pos + 1, 0))
    return over


def unstring(src, delims, intos, pointer=None, tallying=None):
    """UNSTRING.  delims = [(operand, all)], intos = [(field, delimiter-in, count-in)].
    Returns the overflow condition."""
    data = _opbytes(src)
    n = len(data)
    if pointer is not None:
        p = get_dec(pointer).int()
    else:
        p = 1
    if p < 1 or p > n:
        return True
    pos = p - 1
    dl = [(_opbytes(d), a) for d, a in delims]
    count = 0
    over = False
    k = 0
    while k < len(intos):
        if pos >= n:
            break
        tgt, din, cin = intos[k]
        start = pos
        found = None
        if dl:
            i = pos
            while i < n:
                for d, a in dl:
                    if d and data[i:i + len(d)] == d:
                        found = (d, a)
                        break
                if found:
                    break
                i += 1
            end = i
        else:
            end = min(n, pos + tgt.len) if tgt.cat != "N" else min(n, pos + _ndigits_any(tgt))
        part = data[start:end]
        if found:
            d, a = found
            pos = end + len(d)
            if a:
                while data[pos:pos + len(d)] == d:
                    pos += len(d)
        else:
            pos = end
        move(strlit(part), tgt)
        if din is not None:
            move(strlit(found[0]) if found else SPACE, din)
        if cin is not None:
            store(cin, Dec(len(part), 0))
        count += 1
        k += 1
    if pos < n:
        over = True
    if pointer is not None:
        store(pointer, Dec(pos + 1, 0))
    if tallying is not None:
        store(tallying, get_dec(tallying) + Dec(count, 0))
    return over


def _ndigits_any(f):
    if f.usage == "D":
        return _ndigits(f)
    return f.digits


def _region(data, before, after):
    """[lo, hi) of the INSPECT region for BEFORE / AFTER INITIAL."""
    lo, hi = 0, len(data)
    if after is not None:
        a = _opbytes(after)
        k = data.find(a)
        if k < 0:
            return 0, 0
        lo = k + len(a)
    if before is not None:
        b = _opbytes(before)
        k = data.find(b, lo) if False else data.find(b)
        if k >= 0:
            hi = k
    if hi < lo:
        hi = lo
    return lo, hi


def _inspect_scan(data, phrases):
    """Left-to-right INSPECT scan.  phrases: lists [mode, value, lo, hi, active, ...].
    Returns [(phrase index, position, length)] of the matches (TRAILING phrases excluded).
    At each position the first phrase (in order) that matches wins; a LEADING phrase stops
    at the first position of its region where it does not match."""
    n = len(data)
    out = []
    i = 0
    while i < n:
        hit = -1
        ln = 1
        for idx, ph in enumerate(phrases):
            mode, v, lo, hi, active = ph[0], ph[1], ph[2], ph[3], ph[4]
            if not active or mode == "TRAILING" or i < lo or i >= hi:
                continue
            if mode == "CHARACTERS":
                hit = idx
                break
            if v and i + len(v) <= hi and data[i:i + len(v)] == v:
                hit = idx
                ln = len(v)
                break
        for idx, ph in enumerate(phrases):
            if ph[0] == "LEADING" and ph[4] and idx != hit and ph[2] <= i + ln - 1 and i < ph[3]:
                ph[4] = False
        if hit >= 0:
            out.append((hit, i, ln))
            if phrases[hit][0] == "FIRST":
                phrases[hit][4] = False
            i += ln
        else:
            i += 1
    return out


def _trailing(data, v, lo, hi):
    """Positions of the trailing occurrences of v in data[lo:hi] (right to left)."""
    res = []
    j = hi
    while v and j - len(v) >= lo and data[j - len(v):j] == v:
        j -= len(v)
        res.append(j)
    return res


def _inspect_data(f):
    return f.bytes()


def inspect_tally(f, items):
    """items: (counter, mode, value, before, after); mode ALL/LEADING/FIRST/TRAILING/CHARACTERS."""
    data = _inspect_data(f)
    phrases = []
    for counter, mode, value, before, after in items:
        lo, hi = _region(data, before, after)
        v = None if value is None else _opbytes(value)
        phrases.append([mode, v, lo, hi, True])
    counts = [0] * len(phrases)
    for idx, ph in enumerate(phrases):
        if ph[0] == "TRAILING":
            counts[idx] = len(_trailing(data, ph[1], ph[2], ph[3]))
    for idx, _pos, _ln in _inspect_scan(data, phrases):
        counts[idx] += 1
    for (counter, _m, _v, _b, _a), cnt in zip(items, counts):
        store(counter, get_dec(counter) + Dec(cnt, 0))


def _by_bytes(by, n):
    b = _opbytes(by)
    if isinstance(by, Fig) or (isinstance(by, Field) and by.all_lit):
        return (b * (n + 1))[:n]
    return b[:n].ljust(n, b" ") if len(b) < n else b[:n]


def inspect_replace(f, items):
    """items: (mode, value, by, before, after)."""
    orig = _inspect_data(f)
    data = bytearray(orig)
    phrases = []
    for mode, value, by, before, after in items:
        lo, hi = _region(orig, before, after)
        v = None if value is None else _opbytes(value)
        phrases.append([mode, v, lo, hi, True, by])
    for ph in phrases:
        if ph[0] == "TRAILING":
            v = ph[1]
            for j in _trailing(orig, v, ph[2], ph[3]):
                data[j:j + len(v)] = _by_bytes(ph[5], len(v))
    for idx, pos, ln in _inspect_scan(orig, phrases):
        data[pos:pos + ln] = _by_bytes(phrases[idx][5], ln)
    f.buf[f.off:f.off + f.len] = bytes(data)


def inspect_convert(f, src, to, before=None, after=None):
    data = bytearray(f.bytes())
    lo, hi = _region(bytes(data), before, after)
    a = _opbytes(src)
    if isinstance(to, Fig) or (isinstance(to, Field) and to.all_lit):
        b = (to.pat if isinstance(to, Fig) else to.bytes())
        b = (b * (len(a) + 1))[:len(a)]
    else:
        b = _opbytes(to)
    table = {}
    for x, y in zip(a, b):
        if x not in table:
            table[x] = y
    for i in range(lo, hi):
        c = data[i]
        if c in table:
            data[i] = table[c]
    f.buf[f.off:f.off + f.len] = bytes(data)


# --------------------------------------------------------------------------- run-time system

_ACCEPT_MAX = 8191


class Runtime(object):
    """Standard input/output of one run."""

    def __init__(self, stdin, stdout, workdir):
        self.stdin = stdin
        self.stdout = stdout
        self.workdir = workdir
        self.files = []
        self.eof = False

    def display(self, items, no_advancing=False, stderr=False):
        data = b"".join(display_bytes(x) for x in items)
        if not no_advancing:
            data += b"\n"
        if stderr:
            try:
                sys.stdout.flush()
                getattr(sys.stderr, "buffer", sys.stderr).write(data)
                sys.stderr.flush()
            except Exception:
                pass
            return
        self.stdout.write(data)

    def _readline(self):
        if self.eof:
            return None
        line = bytearray()
        while len(line) < _ACCEPT_MAX:
            c = self.stdin.read(1)
            if not c:
                self.eof = True
                if not line:
                    return None
                break
            if c == b"\n":
                break
            line += c
        return bytes(line)

    def accept(self, f):
        line = self._readline()
        if line is None:
            if f.cat in ("N", "E"):
                _move_fig(ZERO, f)
            else:
                f.buf[f.off:f.off + f.len] = b" " * f.len
            return
        if b"\x03" in line:
            self.finish()
            raise Abort(2, "interrupted")
        if f.cat == "N" and f.usage == "D":
            line = line[:f.len]
        move(strlit(line), f)

    def finish(self):
        for fh in self.files:
            try:
                fh._shutdown()
            except Exception:
                pass
        try:
            self.stdout.flush()
        except Exception:
            pass


class LineFile(object):
    """A LINE SEQUENTIAL file."""

    def __init__(self, rt, name, assign, record, record_max, status=None):
        self.rt = rt
        self.name = name
        self.assign = assign
        self.record = record
        self.record_max = record_max
        self.status = status
        self.fh = None
        self.mode = None
        self.at_eof = False
        rt.files.append(self)

    def _path(self):
        return os.path.join(self.rt.workdir, self.assign)

    def _done(self, code, handled=False):
        if self.status is not None:
            move(strlit(code), self.status)
        if code[:1] in (b"0",) or (code == b"10" and handled):
            return code
        if code == b"10" and handled:
            return code
        if self.status is None:
            self.rt.finish()
            raise Abort(1, "file error %s on %s" % (code.decode(), self.name))
        return code

    def open(self, mode):
        if self.fh is not None:
            return self._done(b"41")
        try:
            if mode == "INPUT":
                self.fh = open(self._path(), "rb")
            elif mode == "OUTPUT":
                self.fh = open(self._path(), "wb")
            else:
                if not os.path.isfile(self._path()):
                    raise OSError("missing")
                self.fh = open(self._path(), "ab")
        except OSError:
            self.fh = None
            return self._done(b"35")
        self.mode = mode
        self.at_eof = False
        return self._done(b"00")

    def close(self):
        if self.fh is None:
            return self._done(b"42")
        self._shutdown()
        return self._done(b"00")

    def _shutdown(self):
        if self.fh is not None:
            try:
                self.fh.close()
            finally:
                self.fh = None
                self.mode = None

    def read(self, has_at_end=False):
        if self.fh is None or self.mode != "INPUT":
            self._done(b"47")
            return 2
        if self.at_eof:
            self._done(b"46")
            return 2
        line = bytearray()
        got = False
        while True:
            c = self.fh.read(1)
            if not c:
                break
            if c == b"\n":
                got = True
                break
            if c == b"\r":
                continue        # observed: carriage returns are dropped
            got = True
            line += c
        if not got:
            self.at_eof = True
            self._done(b"10", has_at_end)
            return 1
        rec = self.record
        n = self.record_max
        data = bytes(line[:n]).ljust(n, b" ")
        rec.buf[rec.off:rec.off + n] = data
        self._done(b"00")
        return 0

    def write(self, rec):
        if self.fh is None or self.mode not in ("OUTPUT", "EXTEND"):
            return self._done(b"48")
        data = bytes(rec.buf[rec.off:rec.off + rec.len]).rstrip(b" ")
        try:
            self.fh.write(data + b"\n")
        except OSError:
            return self._done(b"30")
        return self._done(b"00")
