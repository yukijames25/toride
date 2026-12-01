"""The differential-testing loop: run reference and candidate, compare, report.

A report can only ever say "no difference was observed on these inputs".  It
never proves two programs equivalent.
"""
from __future__ import annotations

import itertools
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Iterator

from .targets import Target
from .testcase import Diff, Observation, TestCase, compare


@dataclass
class Failure:
    """One input on which the candidate did not behave like the reference."""

    case: TestCase
    diff: Diff
    reference: Observation
    candidate: Observation
    minimized: TestCase | None = None
    minimized_diff: Diff | None = None

    @property
    def kind(self) -> str:
        if self.candidate.timed_out:
            return "candidate-timeout"
        if self.candidate.error:
            return "candidate-error"
        return "different"

    def to_dict(self) -> dict:
        return {
            "id": self.case.id, "origin": self.case.origin, "kind": self.kind,
            "channels": self.diff.channel_names,
            "diff": self.diff.to_dict(),
            "case": self.case.to_dict(),
            "reference": self.reference.to_dict(),
            "candidate": self.candidate.to_dict(),
            "minimized_case": self.minimized.to_dict() if self.minimized else None,
            "minimized_diff": self.minimized_diff.to_dict() if self.minimized_diff else None,
        }

    def render(self) -> str:
        lines = [f"case {self.case.id} ({self.case.origin}, {self.case.size()} input bytes): {self.kind}"]
        lines.append(self.diff.render())
        if self.minimized is not None and self.minimized_diff is not None:
            lines.append(f"  minimized to {self.minimized.size()} input bytes:")
            if self.minimized.stdin:
                lines.append(f"    stdin: {self.minimized.stdin[:200]!r}")
            for name, data in sorted(self.minimized.files.items()):
                lines.append(f"    file {name}: {data[:200]!r}")
            lines.append("  " + self.minimized_diff.render().replace("\n", "\n  "))
        return "\n".join(lines)


@dataclass
class DiffReport:
    """Outcome of ``differential_test``.

    total = equal + different + reference_timeout + reference_error.
    ``different`` counts every case where the candidate did not match a
    reference that completed; ``candidate_error`` (crash / exception) and
    ``candidate_timeout`` are sub-counts of it.  Cases the reference itself
    could not complete are not comparable and are only counted.
    """

    total: int = 0
    equal: int = 0
    different: int = 0
    reference_timeout: int = 0
    reference_error: int = 0
    candidate_error: int = 0
    candidate_timeout: int = 0
    failures: list[Failure] = field(default_factory=list)
    failures_omitted: int = 0            # failures beyond max_failures (counted, not stored)
    by_origin: dict[str, dict[str, int]] = field(default_factory=dict)
    channels: dict[str, int] = field(default_factory=dict)
    elapsed: float = 0.0
    reference_seconds: float = 0.0
    candidate_seconds: float = 0.0
    reference_name: str = ""
    candidate_name: str = ""

    @property
    def ok(self) -> bool:
        """True when no difference was observed (NOT a proof of equivalence)."""
        return self.different == 0

    @property
    def compared(self) -> int:
        return self.equal + self.different

    def to_dict(self) -> dict:
        return {
            "reference": self.reference_name, "candidate": self.candidate_name,
            "total": self.total, "equal": self.equal, "different": self.different,
            "reference_timeout": self.reference_timeout, "reference_error": self.reference_error,
            "candidate_error": self.candidate_error, "candidate_timeout": self.candidate_timeout,
            "compared": self.compared, "ok": self.ok,
            "by_origin": self.by_origin, "channels": self.channels,
            "elapsed": round(self.elapsed, 3),
            "reference_seconds": round(self.reference_seconds, 3),
            "candidate_seconds": round(self.candidate_seconds, 3),
            "failures_omitted": self.failures_omitted,
            "failures": [f.to_dict() for f in self.failures],
            "note": "equal means: no difference observed on the tested inputs; "
                    "this is not a proof of equivalence",
        }

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=True, sort_keys=False)

    def summary(self) -> str:
        s = (f"{self.total} cases: {self.equal} equal, {self.different} different "
             f"(candidate error {self.candidate_error}, candidate timeout {self.candidate_timeout}), "
             f"reference timeout {self.reference_timeout}, reference error {self.reference_error}")
        return s

    def render(self, max_failures: int = 5) -> str:
        out = [self.summary()]
        for f in self.failures[:max_failures]:
            out.append("")
            out.append(f.render())
        rest = len(self.failures) - max_failures + self.failures_omitted
        if rest > 0:
            out.append(f"\n... and {rest} more failing case(s)")
        return "\n".join(out)

    def merge(self, other: "DiffReport") -> "DiffReport":
        """Add another report's counts and failures to this one."""
        for name in ("total", "equal", "different", "reference_timeout", "reference_error",
                     "candidate_error", "candidate_timeout", "failures_omitted", "elapsed",
                     "reference_seconds", "candidate_seconds"):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.failures.extend(other.failures)
        for origin, counts in other.by_origin.items():
            mine = self.by_origin.setdefault(origin, {})
            for k, v in counts.items():
                mine[k] = mine.get(k, 0) + v
        for k, v in other.channels.items():
            self.channels[k] = self.channels.get(k, 0) + v
        self.reference_name = self.reference_name or other.reference_name
        self.candidate_name = self.candidate_name or other.candidate_name
        return self


# --------------------------------------------------------------------------
# minimization
# --------------------------------------------------------------------------
def _reduce_lines(data: bytes, still_fails: Callable[[bytes], bool], budget: list[int]) -> bytes:
    """Greedy delta debugging over lines: drop chunks while the failure persists."""
    lines = data.splitlines(keepends=True)
    chunk = max(1, len(lines) // 2)
    while lines and budget[0] > 0:
        i = 0
        removed = False
        while i < len(lines) and budget[0] > 0:
            trial = lines[:i] + lines[i + chunk:]
            budget[0] -= 1
            if still_fails(b"".join(trial)):
                lines = trial
                removed = True
            else:
                i += chunk
        if chunk == 1 and not removed:
            break
        chunk = max(1, chunk // 2) if chunk > 1 else 1
    return b"".join(lines)


def minimize_case(reference: Target, candidate: Target, case: TestCase,
                  max_runs: int = 40) -> tuple[TestCase, Diff] | None:
    """Try to shrink a failing case by dropping stdin lines, file records and
    whole files while reference and candidate still differ.  Returns the
    smaller case and its diff, or None when nothing could be removed."""
    budget = [max_runs]
    best = case
    best_diff: Diff | None = None

    def check(trial: TestCase) -> bool:
        nonlocal best, best_diff
        ref = reference.run(trial)
        if ref.timed_out or ref.error:
            return False
        d = compare(ref, candidate.run(trial))
        if d:
            best, best_diff = trial, d
            return True
        return False

    if case.stdin:
        _reduce_lines(case.stdin, lambda b: check(best.with_(stdin=b)), budget)
    for name in sorted(case.files):
        if budget[0] <= 0:
            break
        data = best.files.get(name)
        if not data:
            continue
        _reduce_lines(data, lambda b, n=name: check(best.with_(files={**best.files, n: b})), budget)
    if best_diff is None or best.size() >= case.size():
        return None
    return best.with_(id=case.id + "-min"), best_diff


# --------------------------------------------------------------------------
# main loop
# --------------------------------------------------------------------------
def _chunks(it: Iterable[TestCase], size: int) -> Iterator[list[TestCase]]:
    it = iter(it)
    while True:
        chunk = list(itertools.islice(it, size))
        if not chunk:
            return
        yield chunk


def differential_test(reference: Target, candidate: Target, cases: Iterable[TestCase], *,
                      minimize: bool = True, max_minimize: int = 10, minimize_runs: int = 40,
                      max_failures: int = 200, stop_after: int | None = None,
                      chunk_size: int = 64,
                      progress: Callable[["DiffReport"], None] | None = None) -> DiffReport:
    """Run every case on both targets and compare (stdout bytes, exit code,
    files written).

    ``cases`` may be a lazy iterable (e.g. the coverage-guided generator).  The
    candidate is not run on cases the reference could not complete.  The first
    ``max_minimize`` failures are minimized (``minimize_runs`` extra runs each
    at most); ``stop_after`` ends the campaign after that many failures.
    """
    report = DiffReport(reference_name=getattr(reference, "name", ""),
                        candidate_name=getattr(candidate, "name", ""))
    t_start = time.perf_counter()
    reference.prepare()
    candidate.prepare()

    def bump(origin: str, key: str) -> None:
        d = report.by_origin.setdefault(origin, {})
        d[key] = d.get(key, 0) + 1

    for chunk in _chunks(cases, chunk_size):
        t0 = time.perf_counter()
        ref_obs = reference.run_many(chunk)
        report.reference_seconds += time.perf_counter() - t0
        runnable = []
        for case, ro in zip(chunk, ref_obs):
            report.total += 1
            bump(case.origin, "total")
            if ro.timed_out:
                report.reference_timeout += 1
                bump(case.origin, "reference_timeout")
            elif ro.error:
                report.reference_error += 1
                bump(case.origin, "reference_error")
            else:
                runnable.append((case, ro))
        t0 = time.perf_counter()
        cand_obs = candidate.run_many([c for c, _ in runnable])
        report.candidate_seconds += time.perf_counter() - t0
        for (case, ro), co in zip(runnable, cand_obs):
            d = compare(ro, co)
            if not d:
                report.equal += 1
                bump(case.origin, "equal")
                continue
            report.different += 1
            bump(case.origin, "different")
            if co.timed_out:
                report.candidate_timeout += 1
            elif co.error:
                report.candidate_error += 1
            for ch in set(d.channel_names):
                key = "file" if ch.startswith("file:") else ch
                report.channels[key] = report.channels.get(key, 0) + 1
            if len(report.failures) >= max_failures:
                report.failures_omitted += 1
                continue
            failure = Failure(case, d, ro, co)
            if minimize and len(report.failures) < max_minimize and not co.timed_out:
                m = minimize_case(reference, candidate, case, minimize_runs)
                if m is not None:
                    failure.minimized, failure.minimized_diff = m
            report.failures.append(failure)
        if progress is not None:
            progress(report)
        if stop_after is not None and report.different >= stop_after:
            break
    report.elapsed = time.perf_counter() - t_start
    return report


def save_failures(report: DiffReport, directory: str | os.PathLike, *,
                  prefer_minimized: bool = True) -> list[str]:
    """Write each failing case as a contract-2 JSON file (for regression
    suites).  With ``prefer_minimized`` the minimized input is saved as
    ``<id>.json`` and the original as ``<id>.orig.json``.  Returns the paths."""
    directory = os.fspath(directory)
    os.makedirs(directory, exist_ok=True)
    paths = []
    for f in report.failures:
        stem = re.sub(r"[^A-Za-z0-9._-]", "_", f.case.id)
        main = f.minimized if (prefer_minimized and f.minimized is not None) else f.case
        path = os.path.join(directory, stem + ".json")
        main.with_(id=f.case.id).save(path)
        paths.append(path)
        if main is not f.case:
            orig = os.path.join(directory, stem + ".orig.json")
            f.case.save(orig)
            paths.append(orig)
    return paths
