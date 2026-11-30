"""Test cases, observations and the strict comparator (DESIGN.md contracts 1 and 2).

A test case is the complete input of one program run: the bytes on standard
input plus the input files placed in the working directory.  An observation is
everything contract 1 calls "output": stdout bytes, exit code and the files
written into the working directory.  Comparison is exact, byte for byte.
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass, field
from typing import Iterable

ORIGINS = ("random", "boundary", "coverage", "sample", "manual")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def check_file_name(name: str) -> str:
    """Reject file names that would escape the working directory."""
    if not name or name.startswith(("/", "\\")) or "\x00" in name:
        raise ValueError(f"unsafe test-case file name: {name!r}")
    parts = name.replace("\\", "/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"unsafe test-case file name: {name!r}")
    return name


@dataclass(frozen=True)
class TestCase:
    """One input: ``stdin`` bytes and ``files`` (name -> bytes) for the work dir."""

    __test__ = False  # not a pytest class

    id: str
    origin: str = "manual"
    stdin: bytes = b""
    files: dict[str, bytes] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.stdin, (bytes, bytearray)):
            raise TypeError("TestCase.stdin must be bytes")
        for name, data in self.files.items():
            check_file_name(name)
            if not isinstance(data, (bytes, bytearray)):
                raise TypeError(f"TestCase.files[{name!r}] must be bytes")

    # -- contract 2 ---------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "origin": self.origin,
            "stdin_b64": _b64(bytes(self.stdin)),
            "files": {name: _b64(bytes(data)) for name, data in sorted(self.files.items())},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TestCase":
        return cls(
            id=str(d["id"]),
            origin=str(d.get("origin", "manual")),
            stdin=_unb64(d.get("stdin_b64", "")),
            files={str(k): _unb64(v) for k, v in (d.get("files") or {}).items()},
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=True, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "TestCase":
        return cls.from_dict(json.loads(text))

    def save(self, path: str | os.PathLike) -> None:
        with open(path, "w", encoding="ascii") as fh:
            fh.write(self.to_json() + "\n")

    @classmethod
    def load(cls, path: str | os.PathLike) -> "TestCase":
        with open(path, "r", encoding="ascii") as fh:
            return cls.from_json(fh.read())

    def with_(self, **changes) -> "TestCase":
        d = {"id": self.id, "origin": self.origin, "stdin": self.stdin, "files": dict(self.files)}
        d.update(changes)
        return TestCase(**d)

    def size(self) -> int:
        return len(self.stdin) + sum(len(v) for v in self.files.values())


def save_cases(cases: Iterable[TestCase], path: str | os.PathLike) -> int:
    """Write cases as JSON Lines (one contract-2 object per line)."""
    n = 0
    with open(path, "w", encoding="ascii") as fh:
        for case in cases:
            fh.write(case.to_json() + "\n")
            n += 1
    return n


def load_cases(path: str | os.PathLike) -> list[TestCase]:
    """Read a contract-2 file: a single object, a JSON array, or JSON Lines."""
    with open(path, "r", encoding="ascii") as fh:
        text = fh.read()
    stripped = text.lstrip()
    if stripped.startswith("["):
        return [TestCase.from_dict(d) for d in json.loads(text)]
    return [TestCase.from_json(line) for line in text.splitlines() if line.strip()]


@dataclass
class Observation:
    """What one run of a program did (contract 1 output side)."""

    stdout: bytes = b""
    exit_code: int | None = None
    files: dict[str, bytes] = field(default_factory=dict)  # created or modified
    timed_out: bool = False
    stderr_tail: str = ""        # recorded only, never compared
    error: str | None = None     # harness-level failure (crash, exception, ...)
    duration: float = 0.0        # seconds, never compared
    coverage: object | None = None  # optional probe data, never compared

    def to_dict(self, max_bytes: int = 4096) -> dict:
        def clip(b: bytes) -> dict:
            return {"len": len(b), "b64": _b64(b[:max_bytes]), "truncated": len(b) > max_bytes}

        return {
            "stdout": clip(self.stdout),
            "exit_code": self.exit_code,
            "files": {k: clip(v) for k, v in sorted(self.files.items())},
            "timed_out": self.timed_out,
            "stderr_tail": self.stderr_tail,
            "error": self.error,
            "duration": round(self.duration, 6),
        }


@dataclass
class ChannelDiff:
    """One differing output channel.

    ``channel`` is ``stdout``, ``exit_code``, ``file:<NAME>``, ``timeout`` or
    ``error``.  For byte channels ``offset`` is the first differing byte and
    ``line`` the 1-based line containing it.
    """

    channel: str
    message: str
    offset: int | None = None
    line: int | None = None
    expected: str = ""   # short context, repr-escaped
    actual: str = ""

    def to_dict(self) -> dict:
        return {
            "channel": self.channel, "message": self.message, "offset": self.offset,
            "line": self.line, "expected": self.expected, "actual": self.actual,
        }

    def render(self) -> str:
        out = [f"[{self.channel}] {self.message}"]
        if self.expected or self.actual:
            out.append(f"    expected: {self.expected}")
            out.append(f"    actual:   {self.actual}")
        return "\n".join(out)


@dataclass
class Diff:
    """Structured difference between a reference and a candidate observation."""

    channels: list[ChannelDiff] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.channels)

    @property
    def channel_names(self) -> list[str]:
        return [c.channel for c in self.channels]

    def to_dict(self) -> dict:
        return {"channels": [c.to_dict() for c in self.channels]}

    def render(self) -> str:
        return "\n".join(c.render() for c in self.channels)

    __str__ = render


def _show(b: bytes) -> str:
    """Printable ASCII as is, everything else as \\xNN (unambiguous for SJIS etc.)."""
    out = []
    for c in b:
        if c == 0x5C:
            out.append("\\\\")
        elif 0x20 <= c < 0x7F:
            out.append(chr(c))
        elif c == 0x0A:
            out.append("\\n")
        elif c == 0x0D:
            out.append("\\r")
        elif c == 0x09:
            out.append("\\t")
        else:
            out.append(f"\\x{c:02x}")
    return '"' + "".join(out) + '"'


def _line_bounds(data: bytes, offset: int) -> tuple[int, int, int]:
    """(1-based line number, line start, line end) of the line holding offset."""
    offset = min(offset, len(data))
    start = data.rfind(b"\n", 0, offset) + 1
    end = data.find(b"\n", offset)
    if end < 0:
        end = len(data)
    return data.count(b"\n", 0, start) + 1, start, end


def diff_bytes(channel: str, expected: bytes, actual: bytes, context: int = 60) -> ChannelDiff | None:
    """First difference between two byte strings, or None when identical."""
    if expected == actual:
        return None
    n = min(len(expected), len(actual))
    offset = n
    # locate the first differing byte (chunked so large outputs stay cheap)
    lo = 0
    while lo < n:
        hi = min(n, lo + 4096)
        if expected[lo:hi] != actual[lo:hi]:
            offset = next(i for i in range(lo, hi) if expected[i] != actual[i])
            break
        lo = hi
    line, e_start, e_end = _line_bounds(expected, offset)
    _, a_start, a_end = _line_bounds(actual, offset)
    col = offset - e_start

    def ctx(data: bytes, start: int, end: int) -> str:
        if end - start <= 2 * context:
            return _show(data[start:end])
        lo_ = max(start, offset - context)
        hi_ = min(end, offset + context)
        return ("..." if lo_ > start else "") + _show(data[lo_:hi_]) + ("..." if hi_ < end else "")

    if offset == n:
        longer = "expected" if len(expected) > len(actual) else "actual"
        msg = (f"lengths differ (expected {len(expected)} bytes, actual {len(actual)} bytes); "
               f"common prefix ends at offset {offset} (line {line}), {longer} has more data")
    else:
        msg = (f"first difference at byte offset {offset} (line {line}, column {col + 1}); "
               f"expected {len(expected)} bytes, actual {len(actual)} bytes")
    return ChannelDiff(channel, msg, offset, line,
                       ctx(expected, e_start, e_end), ctx(actual, a_start, a_end))


def compare(reference: Observation, candidate: Observation) -> Diff:
    """Strict comparison (contract 1): stdout bytes, exit code, files written.

    stderr is never compared.  A candidate that timed out or failed at harness
    level always differs from a reference that completed.
    """
    channels: list[ChannelDiff] = []
    if candidate.timed_out and not reference.timed_out:
        channels.append(ChannelDiff("timeout", "candidate timed out, reference completed"))
    if reference.timed_out and not candidate.timed_out:
        channels.append(ChannelDiff("timeout", "reference timed out, candidate completed"))
    if candidate.error and not reference.error:
        channels.append(ChannelDiff("error", f"candidate failed: {candidate.error}"))
    if reference.error and not candidate.error:
        channels.append(ChannelDiff("error", f"reference failed: {reference.error}"))
    d = diff_bytes("stdout", reference.stdout, candidate.stdout)
    if d:
        channels.append(d)
    if reference.exit_code != candidate.exit_code:
        channels.append(ChannelDiff(
            "exit_code", f"exit code differs: expected {reference.exit_code}, actual {candidate.exit_code}",
            expected=str(reference.exit_code), actual=str(candidate.exit_code)))
    for name in sorted(set(reference.files) | set(candidate.files)):
        if name not in candidate.files:
            channels.append(ChannelDiff(
                f"file:{name}", f"file {name} written by reference only "
                f"({len(reference.files[name])} bytes)", expected=_show(reference.files[name][:60])))
        elif name not in reference.files:
            channels.append(ChannelDiff(
                f"file:{name}", f"file {name} written by candidate only "
                f"({len(candidate.files[name])} bytes)", actual=_show(candidate.files[name][:60])))
        else:
            d = diff_bytes(f"file:{name}", reference.files[name], candidate.files[name])
            if d:
                channels.append(d)
    return Diff(channels)
