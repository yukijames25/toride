"""Coverage probe for the ORIGINAL COBOL program.

Coverage is measured on the reference program, so the feedback that guides
input generation -- and the coverage figures reported for a test suite -- do
not depend on any translation.

Two mechanisms were evaluated (numbers in docs/DIFFTEST.md):

``gcov`` (chosen)
    A second binary is built with ``cobc -x -g -save-temps -A --coverage -Q --coverage``.
    cobc emits ``#line`` directives, so gcc's instrumentation maps straight
    back to COBOL source lines.  Each run merges its arc counters into
    ``prog.gcda``; the probe reads that small file directly (no gcov process
    per case) and takes the difference to the previous totals.  ``gcov -t`` is
    run only when a line report is requested.
``trace`` (fallback when gcc/gcov are unusable)
    ``cobc -ftraceall`` plus ``COB_SET_TRACE=Y``: the runtime writes one text
    line per executed statement.  Simple, but the trace grows with every loop
    iteration (6x slower on a 1,900-record input) and has no notion of lines
    that were *not* executed.
"""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from .targets import (DEFAULT_MAX_OUTPUT, DEFAULT_TIMEOUT, TargetSetupError, _clean_env,
                      _tmp_root, cobc_available, compile_cobol, flag_runtime_abort,
                      populate_workdir, run_process)
from .testcase import Observation, TestCase

GCDA_MAGIC = 0x67636461          # "gcda"
TAG_FUNCTION = 0x01000000
TAG_ARCS = 0x01A10000


def parse_gcda(data: bytes) -> list[int]:
    """Arc counters of a gcc >= 12 ``.gcda`` file, in file order.

    Layout: magic, version, stamp, checksum, then records ``tag, length`` with
    the length in bytes.  A negative length on a counter record means "that
    many bytes of zero counters, not stored".
    """
    if len(data) < 16:
        raise ValueError("gcda too short")
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic == GCDA_MAGIC:
        end = "<"
    elif struct.unpack_from(">I", data, 0)[0] == GCDA_MAGIC:
        end = ">"
    else:
        raise ValueError("not a gcda file")
    pos = 16
    counters: list[int] = []
    n = len(data)
    while pos + 8 <= n:
        tag, length = struct.unpack_from(end + "Ii", data, pos)
        pos += 8
        if tag == 0:
            break
        if tag == TAG_ARCS:
            if length < 0:
                counters.extend([0] * (-length // 8))
                continue
            k = length // 8
            counters.extend(struct.unpack_from(f"{end}{k}q", data, pos))
        elif length < 0:
            continue
        pos += length
    return counters


def bucket(count: int) -> int:
    """AFL-style hit-count class: distinguishes 1, 2, 3, 4-7, 8-15, 16-31, 32-127, 128+."""
    if count <= 3:
        return count
    if count < 8:
        return 4
    if count < 16:
        return 5
    if count < 32:
        return 6
    if count < 128:
        return 7
    return 8


@dataclass
class CoverageRun:
    """Coverage of one executed case."""

    observation: Observation
    counts: dict[int, int] = field(default_factory=dict)   # arc index (or line) -> hits
    valid: bool = True      # False when no coverage data was produced (timeout, kill)

    @property
    def signature(self) -> frozenset:
        """Feature set for guided search: (arc-or-line id, hit-count class)."""
        return frozenset((k, bucket(v)) for k, v in self.counts.items())

    @property
    def covered(self) -> frozenset:
        return frozenset(self.counts)


@dataclass
class LineCoverage:
    """COBOL source line coverage accumulated by a probe."""

    mode: str
    covered_lines: list[int]
    executable_lines: list[int] | None      # None in trace mode (unknown)
    arcs_covered: int | None = None
    arcs_total: int | None = None
    runs: int = 0

    @property
    def line_percent(self) -> float | None:
        if not self.executable_lines:
            return None
        return 100.0 * len(self.covered_lines) / len(self.executable_lines)

    @property
    def missed_lines(self) -> list[int] | None:
        if self.executable_lines is None:
            return None
        cov = set(self.covered_lines)
        return [n for n in self.executable_lines if n not in cov]

    def to_dict(self) -> dict:
        pct = self.line_percent
        return {
            "mode": self.mode, "runs": self.runs,
            "lines_covered": len(self.covered_lines),
            "lines_executable": None if self.executable_lines is None else len(self.executable_lines),
            "line_percent": None if pct is None else round(pct, 2),
            "missed_lines": self.missed_lines,
            "arcs_covered": self.arcs_covered, "arcs_total": self.arcs_total,
        }


def gcov_available() -> bool:
    return shutil.which("gcov") is not None and shutil.which("gcc") is not None


class CobolCoverageProbe:
    """Runs the original COBOL program instrumented and reports what it executed.

    ``run(case)`` gives the coverage of that single case; the probe also keeps
    running totals, so ``line_coverage()`` reports the COBOL line coverage of
    everything run since the last ``reset()`` -- for any suite, whichever
    generator produced it.  Not thread-safe (runs are sequential by design:
    per-case coverage is the difference of a merged counter file).
    """

    def __init__(self, source_path: str | os.PathLike, *, mode: str = "auto",
                 cache_dir: str | None = None, timeout: float = DEFAULT_TIMEOUT,
                 cobc_flags: Sequence[str] = (), max_output: int = DEFAULT_MAX_OUTPUT) -> None:
        if mode not in ("auto", "gcov", "trace"):
            raise ValueError("mode must be auto, gcov or trace")
        self.source_path = os.path.abspath(os.fspath(source_path))
        self.requested_mode = mode
        self.mode: str | None = None
        self.cache_dir = cache_dir
        self.timeout = timeout
        self.cobc_flags = tuple(cobc_flags)
        self.max_output = max_output
        self._base: str | None = None
        self._seq = 0
        self._totals: dict[int, int] = {}
        self._prev: list[int] | None = None
        self._arc_count: int | None = None
        self.runs = 0

    # -- lifecycle ----------------------------------------------------------
    def prepare(self) -> "CobolCoverageProbe":
        if self._base is not None:
            return self
        if not cobc_available():
            raise TargetSetupError("cobc (GnuCOBOL) not found on PATH")
        mode = self.requested_mode
        build = None
        if mode in ("auto", "gcov"):
            try:
                if not gcov_available():
                    raise TargetSetupError("gcc/gcov not found on PATH")
                build = compile_cobol(
                    self.source_path, cache_dir=self.cache_dir, variant="gcov", keep=(".gcno",),
                    flags=(*self.cobc_flags, "-g", "-save-temps", "-A", "--coverage",
                           "-Q", "--coverage"))
                if not os.path.exists(os.path.join(build, "prog.gcno")):
                    raise TargetSetupError("instrumented build produced no prog.gcno")
                mode = "gcov"
            except TargetSetupError:
                if mode == "gcov":
                    raise
                mode = "trace"
        if mode == "trace":
            build = compile_cobol(self.source_path, cache_dir=self.cache_dir, variant="trace",
                                  flags=(*self.cobc_flags, "-ftraceall"))
        self.mode = mode
        self._build = build
        self._binary = os.path.join(build, "prog")
        self._base = tempfile.mkdtemp(prefix="toride-cov-", dir=_tmp_root())
        self._data = os.path.join(self._base, "data")
        os.mkdir(self._data)
        return self

    def close(self) -> None:
        if self._base:
            shutil.rmtree(self._base, ignore_errors=True)
        self._base = None

    def __enter__(self) -> "CobolCoverageProbe":
        return self.prepare()

    def __exit__(self, *exc) -> None:
        self.close()

    def reset(self) -> None:
        """Forget the accumulated totals (start measuring a new suite)."""
        self.prepare()
        self._totals = {}
        self._prev = None
        self.runs = 0
        for n in os.listdir(self._data):
            os.unlink(os.path.join(self._data, n))

    # -- running ------------------------------------------------------------
    def run(self, case: TestCase) -> CoverageRun:
        self.prepare()
        self._seq += 1
        casedir = os.path.join(self._base, f"c{self._seq}")
        workdir = os.path.join(casedir, "work")
        iodir = os.path.join(casedir, "io")
        os.makedirs(workdir)
        os.mkdir(iodir)
        try:
            populate_workdir(workdir, case)
            if self.mode == "gcov":
                result = self._run_gcov(case, workdir, iodir)
            else:
                result = self._run_trace(case, workdir, iodir)
        finally:
            shutil.rmtree(casedir, ignore_errors=True)
        if result.valid:
            self.runs += 1
            for k, v in result.counts.items():
                self._totals[k] = self._totals.get(k, 0) + v
        return result

    def _run_gcov(self, case: TestCase, workdir: str, iodir: str) -> CoverageRun:
        env = _clean_env({"GCOV_PREFIX": self._data, "GCOV_PREFIX_STRIP": "99"})
        obs = flag_runtime_abort(run_process([self._binary], case, workdir, iodir,
                                             timeout=self.timeout, env=env,
                                             max_output=self.max_output))
        gcda = os.path.join(self._data, "prog.gcda")
        try:
            with open(gcda, "rb") as fh:
                now = parse_gcda(fh.read())
        except (OSError, ValueError, struct.error):
            return CoverageRun(obs, valid=False)
        prev = self._prev
        if prev is None or len(prev) != len(now):
            prev = [0] * len(now)
        self._arc_count = len(now)
        counts = {i: c - p for i, (c, p) in enumerate(zip(now, prev)) if c > p}
        # the counters are only written at normal exit; a killed run adds nothing
        valid = bool(counts) and not obs.timed_out
        self._prev = now
        return CoverageRun(obs, counts if valid else {}, valid)

    _TRACE_LINE = re.compile(rb"Line:\s*(\d+)")

    def _run_trace(self, case: TestCase, workdir: str, iodir: str) -> CoverageRun:
        trace = os.path.join(iodir, "trace")
        env = _clean_env({"COB_SET_TRACE": "Y", "COB_TRACE_FILE": trace})
        obs = run_process([self._binary], case, workdir, iodir, timeout=self.timeout,
                          env=env, max_output=self.max_output)
        counts: dict[int, int] = {}
        try:
            with open(trace, "rb") as fh:
                for m in self._TRACE_LINE.finditer(fh.read()):
                    n = int(m.group(1))
                    counts[n] = counts.get(n, 0) + 1
        except OSError:
            return CoverageRun(obs, valid=False)
        # the trace file is written inside the work dir tree's sibling, never
        # in workdir itself, so "files written" is unaffected
        return CoverageRun(obs, counts, bool(counts) and not obs.timed_out)

    def signature(self, case: TestCase) -> frozenset | None:
        """Feedback callable for the coverage-guided generator (None = no data)."""
        r = self.run(case)
        return r.signature if r.valid else None

    # -- reporting ----------------------------------------------------------
    def line_coverage(self) -> LineCoverage:
        """COBOL line coverage of all runs since the last ``reset()``."""
        self.prepare()
        if self.mode == "trace":
            return LineCoverage("trace", sorted(self._totals), None, runs=self.runs)
        arcs_cov = len(self._totals)
        gcda = os.path.join(self._data, "prog.gcda")
        tmp = tempfile.mkdtemp(prefix="gcov-", dir=self._base)
        try:
            for n in os.listdir(self._build):
                shutil.copy(os.path.join(self._build, n), tmp)
            have_data = os.path.exists(gcda)
            if have_data:
                shutil.copy(gcda, tmp)
            res = subprocess.run(["gcov", "-t", "prog.gcda"], cwd=tmp, capture_output=True,
                                 timeout=120)
            text = res.stdout.decode("utf-8", "replace")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        src_name = "prog" + (os.path.splitext(self.source_path)[1] or ".cob")
        covered: list[int] = []
        executable: list[int] = []
        in_source = False
        for line in text.splitlines():
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            count, lineno = parts[0].strip(), parts[1].strip()
            if lineno == "0":
                if parts[2].startswith("Source:"):
                    in_source = os.path.basename(parts[2][7:].strip()) == src_name
                continue
            if not in_source or count == "-" or not lineno.isdigit():
                continue
            executable.append(int(lineno))
            if count.rstrip("*")[:1].isdigit():
                covered.append(int(lineno))
        if not executable:
            raise TargetSetupError(f"gcov produced no line data: {res.stderr.decode('utf-8', 'replace')[-500:]}")
        return LineCoverage("gcov", sorted(set(covered)), sorted(set(executable)),
                            arcs_covered=arcs_cov, arcs_total=self._arc_count, runs=self.runs)

    def measure(self, cases: Iterable[TestCase]) -> LineCoverage:
        """Reset, run every case, return the suite's COBOL line coverage."""
        self.reset()
        for case in cases:
            self.run(case)
        return self.line_coverage()
