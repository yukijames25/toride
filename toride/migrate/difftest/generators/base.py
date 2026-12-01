"""Shared building blocks for the input generators: turning field values into
the bytes a COBOL program reads, and assembling stdin / input files."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Iterable, Sequence

from ..inputspec import AcceptSpec, FieldSpec, InputSpec, RecordLayout, Terminator
from ..testcase import TestCase

NUM_RE = re.compile(r"[+-]?\d+(\.\d+)?$")

# Shift_JIS (cp932) samples.  0x5C as a trail byte ("ソ", "表", "能") is the
# classic place where byte-wise and character-wise processing disagree.
SJIS_WIDE = [s.encode("cp932") for s in "山田太郎東京都日本語あいうえおアイウソ表能"]
SJIS_HALF_KANA = [bytes([c]) for c in (0xB1, 0xB2, 0xB3, 0xB6, 0xC5, 0xDD, 0xDF)]


# --------------------------------------------------------------------------
# numbers
# --------------------------------------------------------------------------
def field_range(f: FieldSpec) -> tuple[int, int]:
    """Smallest and largest value, in units of 10**-scale."""
    hi = 10 ** f.digits - 1 if f.digits else 0
    return (-hi if f.signed else 0), hi


def clamp(f: FieldSpec, units: int) -> int:
    lo, hi = field_range(f)
    return max(lo, min(hi, units))


def render_number(f: FieldSpec, units: int) -> bytes:
    """Bytes of a numeric field inside a fixed record (zoned / packed / binary)."""
    lo, hi = field_range(f)
    units = max(-hi, min(hi, units))
    neg = units < 0 and f.signed
    digits = str(abs(units)).rjust(f.digits, "0")[-f.digits:] if f.digits else ""
    if f.usage == "COMP-3":
        nib = digits if len(digits) % 2 == 1 else "0" + digits
        nib += ("D" if neg else "C") if f.signed else "F"
        return bytes.fromhex(nib)
    if f.usage in ("COMP", "COMP-5"):
        v = -abs(units) if neg else abs(units)
        return v.to_bytes(f.length, "little" if f.usage == "COMP-5" else "big", signed=True)
    b = bytearray(digits.encode("ascii"))
    if not f.signed:
        return bytes(b)
    if f.sign_separate:
        sign = b"-" if neg else b"+"
        return (sign + bytes(b)) if f.sign_leading else (bytes(b) + sign)
    if neg and b:   # GnuCOBOL ASCII overpunch: negative digit d is chr(0x70 + d)
        idx = 0 if f.sign_leading else len(b) - 1
        b[idx] = 0x70 + (b[idx] - 0x30)
    return bytes(b)


def render_number_text(f: FieldSpec, units: int, pad: bool = False) -> bytes:
    """Text for ACCEPT into an elementary numeric item: ``-12.50`` style."""
    units = clamp(f, units)
    neg = units < 0
    a = abs(units)
    if f.scale > 0:
        s = f"{a // 10 ** f.scale}.{a % 10 ** f.scale:0{f.scale}d}"
        if pad:
            s = s.rjust(f.digits + 1, "0")
    else:
        s = str(a).rjust(f.digits, "0") if pad else str(a)
    return (("-" if neg else "") + s).encode("ascii")


def literal_units(f: FieldSpec, literal: str) -> list[int]:
    """Readings of a numeric literal for field ``f``: as a value at the field's
    scale, and as a raw digit string."""
    if not NUM_RE.match(literal.strip()):
        return []
    try:
        d = Decimal(literal.strip())
    except InvalidOperation:
        return []
    out = []
    scaled = d.scaleb(f.scale)
    if scaled == scaled.to_integral_value():
        out.append(int(scaled))
    else:
        out.append(int(scaled))          # truncated
        out.append(int(scaled) + (1 if d > 0 else -1))
    raw = int(str(abs(d)).replace(".", "")) * (-1 if d < 0 else 1)
    if raw not in out:
        out.append(raw)
    return out


def is_numeric_field(f: FieldSpec) -> bool:
    return f.category in ("numeric", "binary") and f.digits > 0


# --------------------------------------------------------------------------
# records and lines
# --------------------------------------------------------------------------
def nominal_value(f: FieldSpec, layout: RecordLayout, avoid: Sequence[str] = ()) -> bytes:
    """A plain, valid value: the middle of the road every other field keeps
    while one field is being varied."""
    if f.filler:
        return b" " * f.length
    if is_numeric_field(f):
        one = 10 ** f.scale
        units = one if one <= field_range(f)[1] else 1
        return render_number(f, units) if layout.fixed else render_number_text(f, units)
    for lit in f.literals:
        if lit.strip() and lit not in avoid and not NUM_RE.match(lit) and len(lit) <= f.length:
            return lit.encode("latin-1", "replace")
    return b"A"



def build_record(layout: RecordLayout, values: dict[str, bytes] | None = None, *,
                 avoid: Sequence[str] = (), strip: bool = False) -> bytes:
    """One line (no newline) laid out per ``layout``; unspecified fields are nominal.

    A value longer than its field spills into the following bytes (and is
    overwritten by the next field unless that one is the last): this is how a
    multi-byte character is made to straddle a field boundary.
    """
    values = values or {}
    if layout.delimiter is not None:
        d = layout.delimiter.encode("latin-1", "replace")
        parts = []
        for f in layout.fields:
            v = values.get(f.name)
            if v is None:
                v = nominal_value(f, layout, avoid)
            parts.append(v.replace(d, b"_") if d else v)   # a value never adds a separator
        return d.join(parts)
    if not layout.is_group:
        f = layout.fields[0]
        v = values.get(f.name)
        return v if v is not None else nominal_value(f, layout, avoid)
    buf = bytearray(b" " * layout.length)
    for f in layout.fields:
        v = values.get(f.name)
        if v is None:
            v = nominal_value(f, layout, avoid)
        end = f.offset + len(v)
        if end > len(buf):
            buf.extend(b" " * (end - len(buf)))
        buf[f.offset:end] = v
        if len(v) < f.length and not is_numeric_field(f):
            pass  # already space padded
    out = bytes(buf)
    return out.rstrip(b" ") if strip else out


def join_lines(lines: Iterable[bytes], final_newline: bool = True) -> bytes:
    lines = list(lines)
    if not lines:
        return b""
    return b"\n".join(lines) + (b"\n" if final_newline else b"")


def terminator_values(spec: InputSpec) -> list[str]:
    return [t.value for t in spec.terminators if t.strong]


def terminator_line(spec: InputSpec, term: Terminator) -> bytes:
    acc = spec.accepts[term.accept_index]
    if term.field == "":
        v = term.value.encode("latin-1", "replace")
        return b"" if not v.strip() else v
    f = acc.layout.field(term.field)
    value = term.value.encode("latin-1", "replace")
    if f is not None and is_numeric_field(f):
        units = literal_units(f, term.value)
        if units:
            value = render_number(f, units[0]) if acc.layout.fixed else render_number_text(f, units[0])
    return build_record(acc.layout, {term.field: value}, strip=True)


def tail_candidates(spec: InputSpec, samples: Sequence[TestCase] = ()) -> tuple[list[bytes], bool]:
    """Lines that plausibly end the program's input loop, best first.

    Returns ``(lines, needed)``; ``needed`` is False when end of input alone
    (ACCEPT then yields a blank record) already satisfies a loop condition.
    """
    strong = [t for t in spec.terminators if t.strong]
    lines: list[bytes] = []
    for t in strong:
        if t.value.strip():
            line = terminator_line(spec, t)
            if line not in lines:
                lines.append(line)
    blank_ok = any(not t.value.strip() for t in strong)
    if lines:
        return lines, not blank_ok
    for s in samples:   # the last line of a sample is usually an end marker
        parts = s.stdin.split(b"\n")
        while parts and not parts[-1].strip():
            parts.pop()
        if parts and parts[-1] not in lines:
            lines.append(parts[-1])
    for t in spec.terminators:
        if not t.strong:
            line = terminator_line(spec, t)
            if line not in lines:
                lines.append(line)
    return lines[:6], False


def default_tail(spec: InputSpec, samples: Sequence[TestCase] = ()) -> tuple[list[bytes], bool]:
    """The line(s) to append so that the program's input loop ends.

    With a terminator taken from an UNTIL condition that is one line.  Without
    one, every plausible candidate is appended (the first that works ends the
    run, the rest is never read).  ``needed`` is True when the program is
    expected to loop forever without the terminator -- such inputs only cost
    a timeout on the reference and are avoided.
    """
    lines, needed = tail_candidates(spec, samples)
    if any(t.strong and t.value.strip() for t in spec.terminators):
        return lines[:1], needed
    return lines[:4], False


def stdin_plan(spec: InputSpec, repeats: int) -> list[int]:
    """Order of ACCEPT layouts for the stdin lines: ACCEPTs outside loops once,
    each run of consecutive in-loop ACCEPTs ``repeats`` times."""
    plan: list[int] = []
    i = 0
    n = len(spec.accepts)
    any_loop = any(a.in_loop for a in spec.accepts)
    if not any_loop:
        return list(range(n)) * max(1, repeats) if n else []
    while i < n:
        if not spec.accepts[i].in_loop:
            plan.append(i)
            i += 1
            continue
        j = i
        while j < n and spec.accepts[j].in_loop:
            j += 1
        plan.extend(list(range(i, j)) * repeats)
        i = j
    return plan


def loop_accepts(spec: InputSpec) -> list[int]:
    idx = [i for i, a in enumerate(spec.accepts) if a.in_loop]
    return idx or list(range(len(spec.accepts)))


def fit_sjis(length: int, chars: Sequence[bytes], start: int = 0) -> bytes:
    """Whole double-byte characters, at most ``length`` bytes."""
    out = b""
    k = start
    while len(out) + 2 <= length:
        out += chars[k % len(chars)]
        k += 1
    return out


def case_id(prefix: str, n: int) -> str:
    return f"{prefix}-{n:06d}"
