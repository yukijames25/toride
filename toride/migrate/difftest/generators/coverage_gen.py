"""Coverage-guided mutational generation.

Greybox search in the style of AFL, driven by a ``feedback`` callable that
returns the set of coverage features one input exercised (for the original
COBOL program: ``CobolCoverageProbe.signature``).  Inputs that reach a feature
never seen before join the corpus and are mutated further.  Mutations work at
field level (using the input spec: replace one field by a random, boundary or
literal value; duplicate, drop, swap, insert records) and at byte level.

Every executed input is yielded as a test case -- ``budget`` is the number of
executions, so the three strategies are compared at equal cost.
"""
from __future__ import annotations

import random
from typing import Callable, Hashable, Iterable, Iterator, Sequence

from ..inputspec import InputSpec, RecordLayout
from ..testcase import TestCase
from . import base, boundary_gen, random_gen

Feedback = Callable[[TestCase], "Iterable[Hashable] | None"]
MAX_CASE_BYTES = 64 * 1024


class CoverageGuidedGenerator:
    """Iterable of test cases; after iteration ``corpus`` holds the inputs that
    increased coverage and ``features`` everything that was reached."""

    def __init__(self, spec: InputSpec, budget: int, seed: int = 0, *, feedback: Feedback,
                 samples: Sequence[TestCase] = (), seed_fraction: float = 0.1,
                 id_prefix: str = "cov") -> None:
        if feedback is None:
            raise ValueError("coverage-guided generation needs a feedback callable")
        self.spec = spec
        self.budget = budget
        self.seed = seed
        self.feedback = feedback
        self.samples = list(samples)
        self.seed_fraction = seed_fraction
        self.id_prefix = id_prefix
        self.rnd = random.Random(f"toride-coverage-{seed}")
        self.corpus: list[TestCase] = []
        self.features: set = set()
        self.executions = 0
        self.no_feedback = 0          # executions that produced no coverage data (timeouts)
        self.history: list[tuple[int, int]] = []   # (execution number, features) at each gain
        self._gain: list[int] = []
        self._values_cache: dict[int, list[bytes]] = {}
        self._tails, _ = base.tail_candidates(spec, self.samples)
        self._tail, self._tail_needed = base.default_tail(spec, self.samples)
        self._line_layouts: list[RecordLayout] = [a.layout for a in spec.accepts]

    # -- the search loop ------------------------------------------------------
    def __iter__(self) -> Iterator[TestCase]:
        seen_inputs: set[tuple] = set()
        n_out = 0

        def execute(stdin: bytes, files: dict[str, bytes]):
            nonlocal n_out
            key = (stdin, tuple(sorted(files.items())))
            if key in seen_inputs:
                return None
            seen_inputs.add(key)
            case = TestCase(id=base.case_id(self.id_prefix, n_out), origin="coverage",
                            stdin=stdin, files=files)
            n_out += 1
            self.executions += 1
            sig = self.feedback(case)
            if sig is None:
                self.no_feedback += 1
                return case
            new = set(sig) - self.features
            if new:
                self.features |= new
                self.corpus.append(case)
                self._gain.append(len(new))
                self.history.append((self.executions, len(self.features)))
            return case

        # 1. seeds: samples, the empty input, a few boundary and random cases
        seeds: list[tuple[bytes, dict[str, bytes]]] = [(s.stdin, dict(s.files)) for s in self.samples]
        if not self._tail_needed:
            seeds.append((b"", {}))
        k = max(4, min(40, int(self.budget * self.seed_fraction)))
        sub = self.rnd.randrange(1 << 30)
        for c in boundary_gen.generate(self.spec, k, seed=sub, samples=self.samples):
            seeds.append((c.stdin, dict(c.files)))
        for c in random_gen.generate(self.spec, k, seed=sub, literal_rate=0.3, samples=self.samples,
                                     max_lines=30):
            seeds.append((c.stdin, dict(c.files)))
        for stdin, files in seeds:
            if n_out >= self.budget:
                return
            case = execute(stdin, files)
            if case is not None:
                yield case

        # 2. mutate
        stale = 0
        while n_out < self.budget and stale < self.budget * 20 + 1000:
            if self.corpus:
                parent = self._pick()
            else:   # nothing gave feedback yet: keep sampling at random
                parent = TestCase("seed", stdin=seeds[self.rnd.randrange(len(seeds))][0],
                                  files=seeds[self.rnd.randrange(len(seeds))][1])
            stdin, files = parent.stdin, dict(parent.files)
            for _ in range(self.rnd.choice((1, 1, 1, 2, 2, 3, 4))):
                stdin, files = self._mutate(stdin, files)
            if len(stdin) + sum(len(v) for v in files.values()) > MAX_CASE_BYTES:
                stale += 1
                continue
            case = execute(stdin, files)
            if case is None:
                stale += 1
                continue
            yield case

    def _pick(self) -> TestCase:
        r = self.rnd.random()
        n = len(self.corpus)
        if r < 0.5:       # favour recent discoveries: they sit at the frontier
            return self.corpus[self.rnd.randrange(max(0, n - 8), n)]
        if r < 0.7:       # ... and the entries that found most
            best = sorted(range(n), key=lambda i: -self._gain[i])[:8]
            return self.corpus[self.rnd.choice(best)]
        return self.corpus[self.rnd.randrange(n)]

    # -- mutations ------------------------------------------------------------
    def _field_value(self, layout: RecordLayout) -> tuple[object, bytes]:
        f = self.rnd.choice(layout.fields)
        r = self.rnd.random()
        if r < 0.45:
            key = id(f)
            vals = self._values_cache.get(key)
            if vals is None:
                vals = self._values_cache[key] = boundary_gen.field_values(f, layout, self.spec)
            return f, self.rnd.choice(vals)
        return f, random_gen.random_field(self.rnd, f, layout, self.spec,
                                          literal_rate=0.5 if r < 0.75 else 0.0)

    def _mutate_lines(self, data: bytes, layouts: list[RecordLayout], protect_tail: bool) -> bytes:
        rnd = self.rnd
        final_nl = data.endswith(b"\n")
        lines = data.split(b"\n")
        if final_nl:
            lines.pop()
        # the last line is often the end marker: leave it alone most of the time
        hi = len(lines) - (1 if protect_tail and len(lines) > 1 and rnd.random() < 0.85 else 0)
        op = rnd.randrange(11)
        if not lines or hi <= 0:
            if not layouts:
                return self._mutate_bytes(data.replace(b"\n", b"")) + b"\n"
            op = 4
        if op in (0, 1, 2) and layouts:                      # set one field
            i = rnd.randrange(hi)
            lay = layouts[min(i, len(layouts) - 1)] if rnd.random() < 0.6 else rnd.choice(layouts)
            f, v = self._field_value(lay)
            if lay.delimiter is not None:
                d = lay.delimiter.encode("latin-1", "replace")
                parts = lines[i].split(d)
                k = lay.fields.index(f)
                parts += [b""] * (k + 1 - len(parts))
                parts[k] = v.replace(d, b"_")
                lines[i] = d.join(parts)
            elif lay.is_group:
                b = bytearray(lines[i].ljust(f.offset + len(v)))
                b[f.offset:f.offset + max(len(v), f.length)] = v.ljust(f.length)
                lines[i] = bytes(b)
            else:
                lines[i] = v
        elif op == 3:                                        # duplicate a line (maybe many times)
            i = rnd.randrange(hi)
            lines[i:i] = [lines[i]] * rnd.choice((1, 1, 2, 3, 10, 50))
        elif op == 4 and layouts:                            # insert a fresh random line
            lay = rnd.choice(layouts)
            line = random_gen.random_record(rnd, lay, self.spec, literal_rate=0.5)
            lines.insert(rnd.randrange(max(1, hi + 1)), line)
        elif op == 5:                                        # delete a line
            del lines[rnd.randrange(hi)]
        elif op == 6 and hi >= 2:                            # swap two lines
            i, j = rnd.randrange(hi), rnd.randrange(hi)
            lines[i], lines[j] = lines[j], lines[i]
        elif op == 7 and self._tails:                        # an end marker somewhere
            lines.insert(rnd.randrange(len(lines) + 1), rnd.choice(self._tails))
        elif op == 8 and self.corpus:                        # splice with another corpus entry
            other = rnd.choice(self.corpus).stdin.split(b"\n")
            cut = rnd.randrange(len(lines) + 1)
            lines = lines[:cut] + other[rnd.randrange(len(other)):]
            final_nl = True
            while lines and lines[-1] == b"":
                lines.pop()
        elif op == 9:                                        # arithmetic on a run of digits
            i = rnd.randrange(hi)
            lines[i] = self._bump_digits(lines[i])
        else:                                                # byte level
            i = rnd.randrange(hi)
            lines[i] = self._mutate_bytes(lines[i])
        return base.join_lines(lines, final_nl or rnd.random() < 0.9)

    def _bump_digits(self, line: bytes) -> bytes:
        runs = []
        i = 0
        while i < len(line):
            if 0x30 <= line[i] <= 0x39:
                j = i
                while j < len(line) and 0x30 <= line[j] <= 0x39:
                    j += 1
                runs.append((i, j))
                i = j
            else:
                i += 1
        if not runs:
            return self._mutate_bytes(line)
        i, j = self.rnd.choice(runs)
        if j - i > 1 and self.rnd.random() < 0.5:     # a sub-run: field borders are unknown here
            i = self.rnd.randrange(i, j)
            j = self.rnd.randrange(i + 1, j + 1)
        width = j - i
        v = int(line[i:j]) + self.rnd.choice((-1, 1, -1, 1, 10, -10, 100, -100))
        v %= 10 ** width
        return line[:i] + str(v).rjust(width, "0").encode() + line[j:]

    def _mutate_bytes(self, line: bytes) -> bytes:
        rnd = self.rnd
        b = bytearray(line)
        op = rnd.randrange(6)
        if not b:
            op = 2
        if op == 0:
            b[rnd.randrange(len(b))] ^= 1 << rnd.randrange(8)
        elif op == 1:
            b[rnd.randrange(len(b))] = rnd.choice(random_gen.PRINTABLE)
        elif op == 2:
            pos = rnd.randrange(len(b) + 1)
            b[pos:pos] = bytes(rnd.choice(random_gen.PRINTABLE) for _ in range(rnd.choice((1, 1, 2, 8))))
        elif op == 3:
            i = rnd.randrange(len(b))
            del b[i:i + rnd.choice((1, 1, 2, 4))]
        elif op == 4:
            b[rnd.randrange(len(b))] = rnd.choice(b"0123456789")
        else:
            b[rnd.randrange(len(b))] = rnd.choice((0x20, 0x30, 0x39, 0x2D, 0x2B, 0x81, 0x5C, 0xFF, 0x00))
        out = bytes(b).replace(b"\n", b" ")
        return out

    def _mutate(self, stdin: bytes, files: dict[str, bytes]) -> tuple[bytes, dict[str, bytes]]:
        rnd = self.rnd
        spec = self.spec
        targets = []
        if spec.accepts or stdin:
            targets.append("stdin")
        targets += ["file"] * (2 if spec.files else 0)
        if not targets:
            targets = ["stdin"]
        if rnd.choice(targets) == "stdin":
            layouts = self._line_layouts or [RecordLayout("?", 80, [])]
            layouts = [l for l in layouts if l.fields]
            out = self._mutate_lines(stdin, layouts, protect_tail=True)
            if self._tail_needed and self._tail:
                # an input without its end marker only makes the reference time out
                body = out if out.endswith(b"\n") or not out else out + b"\n"
                if not any(body.endswith(t + b"\n") for t in self._tails):
                    out = body + self._tail[0] + b"\n"
            return out, files
        fs = rnd.choice(spec.files)
        r = rnd.random()
        if fs.file_name not in files or r < 0.03:
            if fs.file_name in files and r < 0.015:
                del files[fs.file_name]                  # missing input file
            else:
                files[fs.file_name] = base.join_lines(
                    [random_gen.random_record(rnd, rnd.choice(fs.layouts), spec, literal_rate=0.5)])
            return stdin, files
        files[fs.file_name] = self._mutate_lines(files[fs.file_name], list(fs.layouts), protect_tail=False)
        return stdin, files


def generate(spec: InputSpec, budget: int, seed: int = 0, *, feedback: Feedback,
             samples: Sequence[TestCase] = (), id_prefix: str = "cov",
             seed_fraction: float = 0.1) -> CoverageGuidedGenerator:
    """Coverage-guided cases.  ``feedback(case)`` returns the coverage features
    the case exercised (any hashables) or None when no data was obtained.

    The returned object is iterable (lazily runs the search) and afterwards
    exposes ``corpus``, ``features``, ``executions`` and ``history``.
    """
    return CoverageGuidedGenerator(spec, budget, seed, feedback=feedback, samples=samples,
                                   id_prefix=id_prefix, seed_fraction=seed_fraction)
