"""Boundary-value generation.

For every input field a systematic list of edge values is derived from its PIC
and from the constants the program compares against; the values are combined
one field at a time first, then pairwise, then as short sequences of records,
until the budget is used up.  Record-count and line-length boundaries come
first because they are few.
"""
from __future__ import annotations

import itertools
import random
from dataclasses import dataclass
from typing import Iterator, Sequence

from ..inputspec import FieldSpec, InputSpec, RecordLayout
from ..testcase import TestCase
from . import base

MANY = 100
FILL = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def numeric_boundaries(f: FieldSpec, spec: InputSpec) -> list[int]:
    """Edge values of a numeric field in units of 10**-scale, most telling first."""
    lo, hi = base.field_range(f)
    one = 10 ** f.scale
    vals: list[int] = [0, 1, hi, hi - 1]
    # values next to every constant the program compares with: the field's own
    # literals first, then every numeric literal of the PROCEDURE DIVISION
    for lit in list(f.literals) + list(spec.numeric_literals):
        for u in base.literal_units(f, lit):
            vals += [u, u - 1, u + 1]
    vals += [one, one - 1, one + 1, 2, 9, 10, 99, 100, hi // 2, 10 ** max(0, f.digits - 1),
             10 ** max(0, f.digits - 1) - 1]
    # rounding-sensitive endings: ...5 with an even / odd digit before it
    vals += [5, 15, 25, 4, 6, 35, 45, 50, 49, 51, 125, 250, 375, 500, 995, 999, 1005]
    if f.scale > 0:
        half = 5 * 10 ** (f.scale - 1)
        vals += [half, half - 1, half + 1, one + half, 2 * one + half]
    if lo < 0:
        vals += [-1, lo, lo + 1, -5, -15, -25, -one, -(hi // 2)]
        vals += [-v for v in vals[4:24] if v > 0]
    out: list[int] = []
    for v in vals:
        if lo <= v <= hi and v not in out:
            out.append(v)
    return out


def text_boundaries(f: FieldSpec, spec: InputSpec, in_group: bool) -> list[bytes]:
    n = f.length
    fill = (FILL * (n // len(FILL) + 2))
    vals: list[bytes] = []
    for lit in f.literals:                      # command codes, end markers, ...
        b = lit.encode("latin-1", "replace")
        vals += [b, b.lower(), b.upper()]
        if len(b) < n:
            vals.append(b + b"X")               # literal plus one more character
        if len(b) > 1:
            vals.append(b[:-1])                 # literal cut short
    for key in spec.table_keys:                 # keys of lookup tables in WORKING-STORAGE
        k = key.rstrip().encode("latin-1", "replace")
        if 0 < len(k) <= n and len(k) * 4 >= n:
            vals.append(k)
    vals += [b"", b"A", fill[:n], fill[:max(0, n - 1)], fill[:n + 1]]   # empty .. one over
    vals += [b"~" * n, b"0" * n, b"a" * n, b" " + fill[:max(0, n - 1)]]
    for lit in spec.string_literals[:12]:       # literals compared with other items
        b = lit.encode("latin-1", "replace")
        if 0 < len(b) <= n:
            vals.append(b)
    if f.category != "alphabetic":
        # Shift_JIS: whole double-byte characters filling the field, ...
        vals.append(base.fit_sjis(n, base.SJIS_WIDE))
        vals.append(base.fit_sjis(n, base.SJIS_WIDE, start=17))     # includes 0x5C trail bytes
        # ... a character whose second byte falls just outside the field, ...
        vals.append(fill[:max(0, n - 1)] + base.SJIS_WIDE[0])
        if n >= 2:
            vals.append(b"A" + base.fit_sjis(n - 1, base.SJIS_WIDE) +
                        (base.SJIS_WIDE[18] if (n - 1) % 2 else b""))
        # ... and half-width katakana (single bytes >= 0xA1)
        vals.append((b"".join(base.SJIS_HALF_KANA) * (n // 7 + 1))[:n])
        vals.append(b"12345678901234567890"[:n])
    out: list[bytes] = []
    for v in vals:
        if v not in out:
            out.append(v)
    return out


def field_values(f: FieldSpec, layout: RecordLayout, spec: InputSpec) -> list[bytes]:
    """Boundary values of one field as record bytes (also used by the coverage mutator)."""
    if f.filler:
        return [b" " * f.length, FILL[:f.length]]
    if base.is_numeric_field(f):
        nums = numeric_boundaries(f, spec)
        if layout.fixed:
            out = [base.render_number(f, u) for u in nums]
            if f.usage == "DISPLAY":
                out += [b" " * f.length, (b" " * f.length + b"5")[-f.length:]]   # blank, space-padded
            if f.also_text:
                out += [(b"A" * f.length), (b"-" + b"1" * f.length)[:f.length], b"1"]
        else:
            out = [base.render_number_text(f, u) for u in nums]
            out += [base.render_number_text(f, u, pad=True) for u in nums[:4]]
            out += [b"", b" ", b"9" * (f.digits + 1), b"1" + b"0" * f.digits]    # empty .. too long
        res: list[bytes] = []
        for v in out:
            if v not in res:
                res.append(v)
        return res
    return text_boundaries(f, spec, layout.fixed)


def _delimiter_variants(layout: RecordLayout, nominal: bytes) -> list[bytes]:
    """Too few / too many / empty fields for a separator-delimited record."""
    if layout.delimiter is None:
        return []
    d = layout.delimiter.encode("latin-1", "replace")
    parts = nominal.split(d)
    return [d.join(parts[:-1]), d.join(parts + [b"EXTRA"]), nominal + d, d + nominal,
            d * (len(parts) - 1), d.join(parts[:1]), nominal.replace(d, d + d, 1),
            nominal.replace(d, b" " + d + b" ")]


@dataclass(frozen=True)
class _Var:
    kind: str          # "stdin" | "file"
    index: int         # accept index / file index
    layout_index: int
    field: FieldSpec
    values: tuple[bytes, ...]


class _Builder:
    def __init__(self, spec: InputSpec, samples: Sequence[TestCase]) -> None:
        self.spec = spec
        self.avoid = base.terminator_values(spec)
        self.tails, _ = base.tail_candidates(spec, samples)
        self.tail, self.tail_needed = base.default_tail(spec, samples)
        self.loop_idx = base.loop_accepts(spec)

    def layout(self, v: _Var) -> RecordLayout:
        if v.kind == "stdin":
            return self.spec.accepts[v.index].layout
        return self.spec.files[v.index].layouts[v.layout_index]

    def nominal_line(self, accept_index: int) -> bytes:
        return base.build_record(self.spec.accepts[accept_index].layout, avoid=self.avoid)

    def nominal_file(self, file_index: int, count: int = 1) -> bytes:
        fs = self.spec.files[file_index]
        rec = base.build_record(fs.layouts[0], avoid=self.avoid)
        return base.join_lines([rec] * count)

    def case(self, overrides: Sequence[dict[tuple, bytes]] = ({},), *, repeats: int | None = None,
             tail: bool = True, stdin_lines: list[bytes] | None = None,
             files: dict[str, bytes] | None = None, strip: bool = False) -> tuple[bytes, dict[str, bytes]]:
        """Build (stdin, files).  Each element of ``overrides`` describes one
        "round" of input: a map (kind, index, layout_index, field name) -> value."""
        spec = self.spec
        if stdin_lines is None:
            stdin_lines = []
            if spec.accepts:
                rounds = len(overrides) if repeats is None else repeats
                plan = base.stdin_plan(spec, rounds)
                seen: dict[int, int] = {}
                for idx in plan:
                    r = seen.get(idx, 0)
                    seen[idx] = r + 1
                    ov = overrides[min(r, len(overrides) - 1)] if overrides else {}
                    lay = spec.accepts[idx].layout
                    vals = {k[3]: v for k, v in ov.items() if k[0] == "stdin" and k[1] == idx}
                    stdin_lines.append(base.build_record(lay, vals, avoid=self.avoid, strip=strip))
                if tail:
                    stdin_lines += self.tail
        out_files: dict[str, bytes] = {}
        for fi, fs in enumerate(spec.files):
            recs = []
            rounds = len(overrides) if repeats is None else repeats
            for r in range(rounds):
                ov = overrides[min(r, len(overrides) - 1)] if overrides else {}
                touched = {k[2] for k in ov if k[0] == "file" and k[1] == fi}
                li = min(touched) if touched else 0
                vals = {k[3]: v for k, v in ov.items() if k[0] == "file" and k[1] == fi and k[2] == li}
                recs.append(base.build_record(fs.layouts[li], vals, avoid=self.avoid, strip=strip))
            out_files[fs.file_name] = base.join_lines(recs)
        if files is not None:
            out_files.update(files)
        return base.join_lines(stdin_lines), out_files


def variables(spec: InputSpec) -> list[_Var]:
    out: list[_Var] = []
    for ai, a in enumerate(spec.accepts):
        for f in a.layout.fields:
            out.append(_Var("stdin", ai, 0, f, tuple(field_values(f, a.layout, spec))))
    for fi, fs in enumerate(spec.files):
        for li, lay in enumerate(fs.layouts):
            for f in lay.fields:
                out.append(_Var("file", fi, li, f, tuple(field_values(f, lay, spec))))
    return out


def _key(v: _Var) -> tuple:
    return (v.kind, v.index, v.layout_index, v.field.name)


def generate(spec: InputSpec, budget: int, seed: int = 0, *, samples: Sequence[TestCase] = (),
             id_prefix: str = "bnd") -> Iterator[TestCase]:
    """Yield at most ``budget`` boundary cases (fewer when the space is exhausted)."""
    rnd = random.Random(f"toride-boundary-{seed}")
    b = _Builder(spec, samples)
    seen: set[tuple] = set()
    count = 0

    def emit(stdin: bytes, files: dict[str, bytes]):
        nonlocal count
        key = (stdin, tuple(sorted(files.items())))
        if key in seen or count >= budget:
            return None
        seen.add(key)
        case = TestCase(id=base.case_id(id_prefix, count), origin="boundary", stdin=stdin, files=files)
        count += 1
        return case

    def structural() -> Iterator[tuple[bytes, dict[str, bytes]]]:
        # record counts: none, one, two, many -- with and without the end marker
        for reps in (1, 0, 2, MANY):
            yield b.case(repeats=reps)
        if not b.tail_needed:       # (would only make the reference loop until the timeout)
            yield b.case(repeats=1, tail=False)
            yield b.case(repeats=0, tail=False)                   # completely empty input
        yield b.case(repeats=1, strip=True)
        for tail in b.tails[1:]:
            yield b.case(stdin_lines=[b.nominal_line(i) for i in base.stdin_plan(spec, 1)] + [tail])
        base_lines = [b.nominal_line(i) for i in base.stdin_plan(spec, 1)]
        # whole-line boundaries for each ACCEPT: empty, blank, one short, exact, one over, long
        for pos, ai in enumerate(base.stdin_plan(spec, 1)):
            lay = spec.accepts[ai].layout
            nominal = base_lines[pos].ljust(lay.length) if lay.fixed else base_lines[pos]
            variants = [b"", b" " * lay.length, nominal[:-1], nominal[:lay.length],
                        nominal + b"X", nominal + b"X" * 60, nominal + b"\r"]
            variants += [l.encode("latin-1", "replace") for l in lay.literals]
            variants += _delimiter_variants(lay, nominal)
            for v in variants:
                lines = list(base_lines)
                lines[pos] = v
                yield b.case(stdin_lines=lines + b.tail)
        if base_lines:
            yield base.join_lines(base_lines + b.tail, final_newline=False), b.case()[1]
        # files: empty, missing, one record, many, no final newline, blank line, short/long record
        for fi, fs in enumerate(spec.files):
            rec = base.build_record(fs.layouts[0], avoid=b.avoid)
            stdin = b.case()[0]
            contents = [b"", rec + b"\n", rec, b"\n", b.nominal_file(fi, 2), b.nominal_file(fi, MANY),
                        rec[:-1] + b"\n", rec + b"X\n", rec + b"X" * 60 + b"\n",
                        rec.rstrip(b" ") + b"\n", rec + b"\r\n", rec + b"\n\n" + rec + b"\n"]
            contents += [v + b"\n" for v in _delimiter_variants(fs.layouts[0], rec)]
            contents += [l.encode("latin-1", "replace") + b"\n" for l in fs.layouts[0].literals]
            for content in contents:
                yield stdin, {**b.case()[1], fs.file_name: content}
            missing = dict(b.case()[1])
            missing.pop(fs.file_name, None)
            yield stdin, missing
            for li in range(1, len(fs.layouts)):
                yield stdin, {**b.case()[1],
                              fs.file_name: base.build_record(fs.layouts[li], avoid=b.avoid) + b"\n"}

    for stdin, files in structural():
        c = emit(stdin, files)
        if c:
            yield c
        if count >= budget:
            return

    vs = [v for v in variables(spec) if v.values]
    # one at a time, round-robin over the fields so a small budget still touches every field
    for rank in range(max((len(v.values) for v in vs), default=0)):
        for v in vs:
            if rank < len(v.values):
                c = emit(*b.case([{_key(v): v.values[rank]}]))
                if c:
                    yield c
                if count >= budget:
                    return

    # pairwise: every pair of fields, every pair of their values, in seeded random order.
    # Combinations are drawn lazily: the full product can be far larger than the budget.
    pairs = list(itertools.combinations(range(len(vs)), 2))
    if pairs:
        sizes = [len(vs[i].values) * len(vs[j].values) for i, j in pairs]
        total = sum(sizes)
        order = None
        if total <= 200000:
            order = [(p, k) for p, s in enumerate(sizes) for k in range(s)]
            rnd.shuffle(order)
        tried = 0
        limit = total if order is not None else budget * 20
        while count < budget and tried < limit:
            if order is not None:
                p, k = order[tried]
            else:
                p = rnd.randrange(len(pairs))
                k = rnd.randrange(sizes[p])
            tried += 1
            i, j = pairs[p]
            vi, vj = vs[i], vs[j]
            a, c2 = divmod(k, len(vj.values))
            ov = {_key(vi): vi.values[a], _key(vj): vj.values[c2]}
            c = emit(*b.case([ov]))
            if c:
                yield c

    # sequences: several boundary records in one run (carried-over state, totals)
    attempts = 0
    while count < budget and vs and attempts < budget * 5:
        attempts += 1
        rounds = []
        for _ in range(rnd.choice((2, 3, 5, 10, 30))):
            ov = {}
            for v in rnd.sample(vs, k=min(len(vs), rnd.choice((1, 2, 3, len(vs))))):
                ov[_key(v)] = rnd.choice(v.values)
            rounds.append(ov)
        c = emit(*b.case(rounds))
        if c:
            yield c
