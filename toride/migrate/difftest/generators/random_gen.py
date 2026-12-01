"""Random input generation: well-formed values drawn from each field's domain.

By default this is a *pure* baseline: it knows the record layouts (so numbers
are digits and fit their PIC) but not the constants the program compares
against.  ``literal_rate`` lets it borrow harvested literals; ``malformed_rate``
makes that share of the cases deliberately ill-formed.
"""
from __future__ import annotations

import random
from typing import Iterator, Sequence

from ..inputspec import FieldSpec, FileSpec, InputSpec, RecordLayout
from ..testcase import TestCase
from . import base

PRINTABLE = bytes(range(0x20, 0x7F))
ALPHA = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def random_units(rnd: random.Random, f: FieldSpec) -> int:
    lo, hi = base.field_range(f)
    r = rnd.random()
    if r < 0.40:
        v = rnd.randint(0, hi)
    elif r < 0.65:
        v = rnd.randint(0, min(hi, 99))
    elif r < 0.85:                      # uniform in the number of digits
        v = rnd.randint(0, 10 ** rnd.randint(1, max(1, f.digits)) - 1)
    else:                               # round numbers
        v = rnd.randint(0, 99) * 10 ** rnd.randint(0, max(0, f.digits - 1))
    v = min(v, hi)
    if lo < 0 and rnd.random() < 0.3:
        v = -v
    return v


def random_text(rnd: random.Random, length: int, *, sjis_rate: float = 0.15,
                alphabetic: bool = False) -> bytes:
    if length <= 0:
        return b""
    n = length if rnd.random() < 0.5 else rnd.randint(0, length)
    if not alphabetic and length >= 2 and rnd.random() < sjis_rate:
        out = b""
        while len(out) < n:
            if n - len(out) >= 2 and rnd.random() < 0.8:
                out += rnd.choice(base.SJIS_WIDE)
            elif rnd.random() < 0.5:
                out += rnd.choice(base.SJIS_HALF_KANA)
            else:
                out += bytes([rnd.choice(PRINTABLE)])
        return out
    pool = ALPHA if alphabetic else PRINTABLE
    out = bytes(rnd.choice(pool) for _ in range(n))
    return out


def random_field(rnd: random.Random, f: FieldSpec, layout: RecordLayout, spec: InputSpec, *,
                 literal_rate: float = 0.0, sjis_rate: float = 0.15) -> bytes:
    if f.filler and rnd.random() < 0.9:
        return b" " * f.length
    if base.is_numeric_field(f) and not (f.also_text and rnd.random() < 0.08):
        units = None
        if literal_rate and rnd.random() < literal_rate:
            pool = [u for lit in (f.literals + spec.numeric_literals) for u in base.literal_units(f, lit)]
            if pool:
                units = base.clamp(f, rnd.choice(pool) + rnd.choice((0, 0, -1, 1)))
        if units is None:
            units = random_units(rnd, f)
        if layout.fixed:
            return base.render_number(f, units)
        if layout.delimiter is not None and f.scale == 0 and rnd.random() < 0.7:
            return str(abs(units)).encode()             # plain digits between separators
        return base.render_number_text(f, units, pad=rnd.random() < 0.5)
    if literal_rate and rnd.random() < literal_rate:
        pool = [l for l in (f.literals or (spec.string_literals + spec.table_keys)) if l.strip()]
        if pool:
            return rnd.choice(pool).encode("latin-1", "replace")[:max(f.length, 1)]
    return random_text(rnd, f.length, sjis_rate=sjis_rate, alphabetic=f.category == "alphabetic")


def random_record(rnd: random.Random, layout: RecordLayout, spec: InputSpec, *,
                  literal_rate: float = 0.0, sjis_rate: float = 0.15) -> bytes:
    values = {f.name: random_field(rnd, f, layout, spec, literal_rate=literal_rate, sjis_rate=sjis_rate)
              for f in layout.fields}
    return base.build_record(layout, values, strip=rnd.random() < 0.3)


def random_count(rnd: random.Random, max_lines: int) -> int:
    r = rnd.random()
    if r < 0.05:
        n = 0
    elif r < 0.30:
        n = 1
    elif r < 0.70:
        n = rnd.randint(2, 5)
    elif r < 0.95:
        n = rnd.randint(6, 30)
    else:
        n = rnd.randint(31, 200)
    return min(n, max_lines)


def corrupt_line(rnd: random.Random, line: bytes, layout: RecordLayout | None) -> bytes:
    """One ill-formed variant of a line (never contains a newline)."""
    kind = rnd.randrange(8)
    if kind == 0:      # garbage bytes (not 0x03: libcob's ACCEPT turns it into SIGINT)
        return bytes(rnd.choice([c for c in range(1, 256) if c not in (3, 10, 13)])
                     for _ in range(rnd.randint(1, max(2, len(line) + 5))))
    if kind == 1:      # overlong
        return line + bytes(rnd.choice(PRINTABLE) for _ in range(rnd.choice((1, 2, 10, 80, 300))))
    if kind == 2:      # short
        return line[:rnd.randint(0, max(0, len(line) - 1))]
    if kind == 3:      # empty
        return b""
    if kind == 4 and layout is not None:    # non-numeric data in a numeric field
        nums = [f for f in layout.fields if base.is_numeric_field(f)]
        if nums and layout.fixed:
            f = rnd.choice(nums)
            b = bytearray(line.ljust(layout.length))
            pos = f.offset + rnd.randrange(max(1, f.length))
            if pos < len(b):
                b[pos] = rnd.choice(b" -+.,Ax/:")
            return bytes(b)
        return rnd.choice([b"abc", b"-", b"1.2.3", b"12a", b" ", b"+-1", b"1e5", b"0x10"])
    if kind == 5:      # high / control bytes sprinkled in
        b = bytearray(line or b" ")
        for _ in range(rnd.randint(1, 3)):
            b[rnd.randrange(len(b))] = rnd.choice((0x00, 0x01, 0x09, 0x7F, 0x80, 0x81, 0xA0, 0xFF, 0x03))
        return bytes(b)
    if kind == 6:      # carriage return at the end (CRLF input)
        return line + b"\r"
    return line[::-1]


def generate(spec: InputSpec, budget: int, seed: int = 0, *, malformed_rate: float = 0.0,
             literal_rate: float = 0.0, sjis_rate: float = 0.15, max_lines: int = 200,
             terminate_rate: float = 0.9, samples: Sequence[TestCase] = (),
             id_prefix: str = "rand") -> Iterator[TestCase]:
    """Yield ``budget`` random cases; the same ``seed`` gives the same cases."""
    rnd = random.Random(f"toride-random-{seed}")
    tails, _ = base.tail_candidates(spec, samples)
    tail, tail_needed = base.default_tail(spec, samples)
    if tail_needed:
        terminate_rate = 1.0        # without the end marker the reference would only time out
    for n in range(budget):
        malformed = rnd.random() < malformed_rate
        lines: list[bytes] = []
        layouts: list[RecordLayout | None] = []
        n_body = 0
        if spec.accepts:
            r = rnd.random()
            k = random_count(rnd, max_lines)
            if r < 0.85:
                plan = base.stdin_plan(spec, k)
            elif r < 0.93:                       # every ACCEPT in order, k times
                plan = list(range(len(spec.accepts))) * max(1, k)
            else:                                # arbitrary order
                plan = [rnd.randrange(len(spec.accepts)) for _ in range(k)]
            plan = plan[:max_lines]
            for idx in plan:
                lay = spec.accepts[idx].layout
                lines.append(random_record(rnd, lay, spec, literal_rate=literal_rate, sjis_rate=sjis_rate))
                layouts.append(lay)
            n_body = len(lines)
            if tail and rnd.random() < (terminate_rate if tail_needed else 0.6):
                chosen = [rnd.choice(tails)] if (len(tail) == 1 and tail_needed) else tail
                lines += chosen
                layouts += [None] * len(chosen)
        files: dict[str, bytes] = {}
        for fs in spec.files:
            recs = []
            for _ in range(random_count(rnd, max_lines)):
                lay = rnd.choice(fs.layouts)
                recs.append(random_record(rnd, lay, spec, literal_rate=literal_rate, sjis_rate=sjis_rate))
            if malformed and recs and rnd.random() < 0.7:
                for _ in range(rnd.randint(1, 3)):
                    i = rnd.randrange(len(recs))
                    recs[i] = corrupt_line(rnd, recs[i], fs.layouts[0])
            if not (malformed and rnd.random() < 0.1):      # sometimes the file is missing
                files[fs.file_name] = base.join_lines(recs, final_newline=not (malformed and rnd.random() < 0.2))
        final_newline = True
        if malformed and lines:
            span = n_body if tail_needed else len(lines)    # keep a needed end marker intact
            for _ in range(rnd.randint(1, 3) if span else 0):
                i = rnd.randrange(span)
                lines[i] = corrupt_line(rnd, lines[i], layouts[i])
            final_newline = rnd.random() >= 0.2
        yield TestCase(id=base.case_id(id_prefix, n), origin="random",
                       stdin=base.join_lines(lines, final_newline), files=files)
