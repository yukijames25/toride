"""Shared pieces of the evaluation scripts (eval/PROTOCOL.md).

Everything here is stdlib-only.  The toride packages are imported lazily so a
script can say clearly which piece is missing.

Suite cache layout (git-ignored)::

    eval/.cache/cases/<set>/<NAME>/<strategy>-<budget>-<seed>.jsonl          contract-2 cases
    eval/.cache/cases/<set>/<NAME>/<strategy>-<budget>-<seed>.ref.jsonl.gz   reference (COBOL) observations
    eval/.cache/cases/<set>/<NAME>/<strategy>-<budget>-<seed>.meta.json      hashes, counts, COBOL coverage

``strategy`` is one of ``samples`` (budget 0, seed 0: the shipped samples),
``random``, ``boundary``, ``coverage`` (suite V) and ``hrandom`` (suite H:
random with malformed_rate=0.3).  Every arm and language reads the same files,
so all candidates see byte-identical cases and the reference runs once.
"""
from __future__ import annotations

import base64
import contextlib
import datetime as _dt
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

EVAL = os.path.join(ROOT, "eval")
CACHE = os.path.join(EVAL, ".cache")
RESULTS = os.path.join(EVAL, "results")

PROTOCOL_SEED = 20261201
PROTOCOL_BUDGET = 1000
PROTOCOL_MUTATION_BUDGETS = (100, 300, 1000)
PROTOCOL_MUTANTS_PER_PROGRAM = 30
H_MALFORMED_RATE = 0.3
SETS = ("dev", "heldout")
V_STRATEGIES = ("samples", "random", "boundary", "coverage")
GENERATED = ("random", "boundary", "coverage")
SUITE_FORMAT = 1            # bump when the cache layout / build procedure changes

NOTE_NOT_PROOF = ("verified means: no difference observed on the tested inputs; "
                  "this is not a proof of equivalence")


class EvalSetupError(RuntimeError):
    """The evaluation cannot run as specified (missing piece, bad argument)."""


# --------------------------------------------------------------------------
# lazy imports
# --------------------------------------------------------------------------
def need(module: str, what: str):
    """Import ``module`` or stop with a message that names the missing piece."""
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError as e:
        raise EvalSetupError(f"{what} is not available yet: cannot import {module} ({e})") from e


def difftest():
    return need("toride.migrate.difftest", "the differential tester")


def backend(lang: str):
    if lang not in ("python", "java"):
        raise EvalSetupError(f"unknown language {lang!r} (python or java)")
    mod = need(f"toride.migrate.backends.{lang}.gen", f"the toride-rule {lang} back end")
    if not hasattr(mod, "translate_file"):
        raise EvalSetupError(f"toride.migrate.backends.{lang}.gen has no translate_file() yet")
    return mod


def cobol_frontend():
    return need("toride.migrate.cobol", "the COBOL front end")


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_tree(directory: str, suffixes: tuple[str, ...] = (".py", ".java")) -> str:
    """Hash of the names and contents of the source files under ``directory``."""
    h = hashlib.sha256()
    for root, dirs, names in os.walk(directory):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for n in sorted(names):
            if n.endswith(suffixes):
                p = os.path.join(root, n)
                h.update(os.path.relpath(p, directory).encode())
                h.update(b"\0")
                h.update(sha256_file(p).encode())
                h.update(b"\n")
    return h.hexdigest()


def rel(path: str | None) -> str | None:
    """Path relative to the repository (results must not depend on where it is checked out)."""
    if path is None:
        return None
    path = os.path.abspath(path)
    return os.path.relpath(path, ROOT) if path.startswith(ROOT + os.sep) else path


def write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def read_json(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _first_line(argv: list[str]) -> str:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return "not found"
    text = (r.stdout or "") + (r.stderr or "")
    lines = [l.strip() for l in text.splitlines()
             if l.strip() and not l.startswith("Picked up JAVA_TOOL_OPTIONS")]
    return lines[0] if lines else "unknown"


def git_info() -> dict:
    """Commit hash and whether tracked files differ from it (read-only git calls)."""
    def run(*argv):
        try:
            r = subprocess.run(["git", "-C", ROOT, *argv], capture_output=True, text=True, timeout=60)
            return r.stdout.strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None
    commit = run("rev-parse", "HEAD")
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"commit": commit or "unknown",
            "tracked_files_modified": None if status is None else len(status.splitlines()),
            "describe": run("describe", "--tags", "--always", "--dirty")}


def tool_versions(extra: tuple[str, ...] = ()) -> dict:
    v = {"python": sys.version.split()[0],
         "cobc": _first_line(["cobc", "--version"]),
         "gcov": _first_line(["gcov", "--version"])}
    if "java" in extra:
        v["javac"] = _first_line(["javac", "-version"])
        v["java"] = _first_line(["java", "-version"])
    if "sast" in extra:
        v["semgrep"] = _first_line(["semgrep", "--version"]) if shutil.which("semgrep") else "not installed"
        v["bandit"] = _first_line(["bandit", "--version"]) if shutil.which("bandit") else "not installed"
    try:
        import toride
        v["toride"] = getattr(toride, "__version__", "unknown")
    except ImportError:
        v["toride"] = "not importable"
    return v


def run_header(kind: str, argv: list[str], extra_tools: tuple[str, ...] = ()) -> dict:
    """Provenance block every result file starts with."""
    return {"kind": kind,
            "date": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
            "argv": list(argv),
            "git": git_info(),
            "tools": tool_versions(extra_tools)}


def conformance(*, seed: int, budget: int | None = None, programs_filter: bool = False,
                extra: list[str] | None = None) -> dict:
    """Does this run use the pre-registered settings?  A run that does not is a
    smoke/exploratory run and must never be reported as a result."""
    why = list(extra or [])
    if seed != PROTOCOL_SEED:
        why.append(f"seed {seed} != {PROTOCOL_SEED}")
    if budget is not None and budget != PROTOCOL_BUDGET:
        why.append(f"budget {budget} != {PROTOCOL_BUDGET}")
    if programs_filter:
        why.append("only a subset of the programs (--programs / --limit)")
    return {"protocol_conformant": not why, "deviations": why}


def log(*a) -> None:
    print(time.strftime("[%H:%M:%S]"), *a, file=sys.stderr, flush=True)


@contextlib.contextmanager
def locked(directory: str):
    """Exclusive lock per directory (several arms may build the same suite)."""
    import fcntl
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, ".lock"), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def ensure_cache_ignored() -> None:
    """eval/.cache holds generated data only; keep it out of git."""
    os.makedirs(CACHE, exist_ok=True)
    gi = os.path.join(CACHE, ".gitignore")
    if not os.path.exists(gi):
        with open(gi, "w", encoding="ascii") as fh:
            fh.write("*\n")


def parallel_map(fn, items: list, jobs: int) -> list:
    """Results in the order of ``items``; one process per item when jobs > 1."""
    if jobs <= 1 or len(items) <= 1:
        return [fn(x) for x in items]
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    ctx = multiprocessing.get_context("spawn")      # no inherited pipes / worker processes
    with ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as pool:
        return list(pool.map(fn, items))


# --------------------------------------------------------------------------
# data sets
# --------------------------------------------------------------------------
@dataclass
class Program:
    set: str
    name: str
    directory: str
    cobol: str


def corpus_dir(set_name: str) -> str:
    if set_name not in SETS:
        raise EvalSetupError(f"unknown set {set_name!r} (choose from {', '.join(SETS)})")
    return os.path.join(EVAL, "corpus", set_name)


def list_programs(set_name: str, only: list[str] | None = None) -> list[Program]:
    """The programs of a set: every ``<NAME>/<NAME>.cob`` (sorted by name)."""
    base = corpus_dir(set_name)
    if not os.path.isdir(base):
        raise EvalSetupError(f"corpus directory not found: {base}")
    out = []
    for n in sorted(os.listdir(base)):
        cob = os.path.join(base, n, n + ".cob")
        if os.path.isfile(cob):
            out.append(Program(set_name, n, os.path.join(base, n), cob))
    if only:
        known = {p.name for p in out}
        missing = [n for n in only if n not in known]
        if missing:
            raise EvalSetupError(f"not in set {set_name}: {', '.join(missing)}")
        out = [p for p in out if p.name in set(only)]
    if not out:
        raise EvalSetupError(f"no programs found in {base}")
    return out


def parse_name_list(text: str | None) -> list[str] | None:
    if not text:
        return None
    return [t.strip() for t in text.split(",") if t.strip()]


# --------------------------------------------------------------------------
# candidates (the migrated program of one arm)
# --------------------------------------------------------------------------
ARMS = ("baseline", "toride-rule")


@dataclass
class Candidate:
    """Where the migrated program is, or why there is none.

    ``problem`` is None, ``unsupported`` or ``build-failed``; ``stage`` says
    where it went wrong (missing / parse / translate / build)."""

    lang: str
    path: str | None = None          # the program file (NAME.py or Main.java)
    directory: str | None = None     # directory that holds it (Java: the source dir)
    problem: str | None = None
    stage: str | None = None
    error: str | None = None
    feature: str | None = None       # UnsupportedFeature.feature
    line: int | None = None
    seconds: float = 0.0

    def info(self) -> dict:
        return {"path": rel(self.path), "problem": self.problem, "stage": self.stage,
                "error": self.error, "unsupported_feature": self.feature, "line": self.line,
                "translate_seconds": round(self.seconds, 3)}


def arm_label(arm: str) -> str:
    """``baseline`` / ``toride-rule`` or, for a directory of provided translations, its name."""
    return arm if arm in ARMS else "provided:" + os.path.basename(os.path.normpath(arm))


def default_workdir(set_name: str, arm: str, lang: str) -> str:
    return os.path.join(CACHE, "work", set_name, arm_label(arm).replace(":", "-"), lang)


def _provided(base: str, set_name: str, name: str, lang: str) -> Candidate:
    """A translation that already exists: ``<base>/[<set>/]<NAME>/<lang>/``."""
    for d in (os.path.join(base, name, lang), os.path.join(base, set_name, name, lang)):
        if not os.path.isdir(d):
            continue
        if lang == "java":
            p = os.path.join(d, "Main.java")
            if os.path.isfile(p):
                return Candidate(lang, p, d)
        else:
            p = os.path.join(d, name + ".py")
            if not os.path.isfile(p):
                others = sorted(n for n in os.listdir(d) if n.endswith(".py") and n != "toride_rt.py")
                p = os.path.join(d, others[0]) if len(others) == 1 else p
            if os.path.isfile(p):
                return Candidate(lang, p, d)
    return Candidate(lang, problem="build-failed", stage="missing",
                     error=f"no {lang} translation of {name} under {rel(base)}")


def translate(cobol: str, out_dir: str, lang: str) -> Candidate:
    """toride-rule translation into ``out_dir`` (emptied first).  Front-end and
    generator errors are recorded, never raised: the program stays in the denominator."""
    gen = backend(lang)
    errors = cobol_frontend()
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    t0 = time.perf_counter()
    try:
        path = gen.translate_file(cobol, out_dir)
    except errors.UnsupportedFeature as e:
        return Candidate(lang, problem="unsupported", stage="translate", error=str(e),
                         feature=str(getattr(e, "feature", "") or str(e)),
                         line=getattr(e, "line", None), seconds=time.perf_counter() - t0)
    except errors.CobolError as e:
        return Candidate(lang, problem="build-failed", stage="parse", error=str(e),
                         line=getattr(e, "line", None), seconds=time.perf_counter() - t0)
    except Exception as e:  # noqa: BLE001 - a translator crash is a result, not a script failure
        tail = "".join(traceback.format_exception_only(type(e), e)).strip()
        where = traceback.extract_tb(e.__traceback__)[-1]
        return Candidate(lang, problem="build-failed", stage="translate",
                         error=f"{tail} [{os.path.basename(where.filename)}:{where.lineno}]",
                         seconds=time.perf_counter() - t0)
    return Candidate(lang, os.fspath(path), out_dir, seconds=time.perf_counter() - t0)


def obtain_candidate(arm: str, prog: Program, lang: str, workdir: str | None) -> Candidate:
    if arm == "baseline":
        return _provided(os.path.join(EVAL, "baseline", prog.set), prog.set, prog.name, lang)
    if arm == "toride-rule":
        wd = workdir or default_workdir(prog.set, arm, lang)
        return translate(prog.cobol, os.path.join(wd, prog.name), lang)
    if os.path.isdir(arm):
        return _provided(os.path.abspath(arm), prog.set, prog.name, lang)
    raise EvalSetupError(f"--arm must be baseline, toride-rule or a directory of translations: {arm!r}")


def make_target(cand: Candidate, timeout: float | None = None):
    """A prepared difftest target for the candidate, or (None, error text)."""
    dt = difftest()
    kw = {} if timeout is None else {"timeout": timeout}
    try:
        if cand.lang == "python":
            with open(cand.path, "rb") as fh:
                compile(fh.read(), cand.path, "exec")
            target = dt.PythonTarget(cand.path, **kw)
        else:
            target = dt.JavaTarget(cand.directory, "Main", **kw)
        target.prepare()
        return target, None
    except (dt.TargetSetupError, SyntaxError, ValueError, OSError) as e:
        return None, f"{type(e).__name__}: {e}"[-3000:]


# --------------------------------------------------------------------------
# suites: generation, caching, reference observations
# --------------------------------------------------------------------------
def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def obs_to_json(case_id: str, obs) -> str:
    return json.dumps({"id": case_id, "stdout": _b64(obs.stdout), "exit_code": obs.exit_code,
                       "files": {k: _b64(v) for k, v in sorted(obs.files.items())},
                       "timed_out": obs.timed_out, "error": obs.error,
                       "stderr_tail": obs.stderr_tail, "duration": round(obs.duration, 6)})


def obs_from_json(line: str):
    d = json.loads(line)
    Observation = difftest().Observation
    return d["id"], Observation(stdout=base64.b64decode(d["stdout"]), exit_code=d["exit_code"],
                                files={k: base64.b64decode(v) for k, v in d["files"].items()},
                                timed_out=d["timed_out"], error=d["error"],
                                stderr_tail=d.get("stderr_tail", ""), duration=d.get("duration", 0.0))


def case_key(case) -> tuple:
    return (bytes(case.stdin), tuple(sorted(case.files.items())))


def cases_digest(cases) -> str:
    h = hashlib.sha256()
    for c in cases:
        h.update(c.to_json().encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def stream_stem(strategy: str, budget: int, seed: int) -> str:
    if strategy == "samples":
        return "samples-0-0"
    return f"{strategy}-{budget}-{seed}"


def stream_dir(prog: Program, cache_root: str | None = None) -> str:
    return os.path.join(cache_root or CACHE, "cases", prog.set, prog.name)


@dataclass
class Stream:
    """One cached case stream with the reference observation of every case."""

    strategy: str
    budget: int
    seed: int
    cases: list
    refs: list
    meta: dict = field(default_factory=dict)
    path: str = ""

    def prefix(self, n: int) -> "Stream":
        """The first ``n`` cases (budgets nest: a smaller budget is a prefix)."""
        return Stream(self.strategy, n, self.seed, self.cases[:n], self.refs[:n], self.meta, self.path)

    def comparable(self) -> int:
        return sum(1 for r in self.refs if not (r.timed_out or r.error))

    def summary(self) -> dict:
        return {"cases": len(self.cases),
                "reference_ok": self.comparable(),
                "reference_timeout": sum(1 for r in self.refs if r.timed_out),
                "reference_error": sum(1 for r in self.refs if r.error and not r.timed_out),
                "sha256": self.meta.get("cases_sha256"),
                "file": rel(self.path),
                "cobol_line_coverage": slim_coverage(self.meta.get("coverage"))}


def slim_coverage(cov: dict | None) -> dict | None:
    if not cov:
        return None
    return {k: cov.get(k) for k in ("mode", "runs", "lines_covered", "lines_executable",
                                    "line_percent", "arcs_covered", "arcs_total")}


def _difftest_digest() -> str:
    dt = difftest()
    return sha256_tree(os.path.dirname(os.path.abspath(dt.__file__)), (".py",))


def _coverage_record(lc) -> dict:
    d = lc.to_dict()
    d.pop("missed_lines", None)
    d["covered_lines"] = list(lc.covered_lines)
    d["executable_lines"] = None if lc.executable_lines is None else list(lc.executable_lines)
    return d


def union_coverage(records: list[dict | None]) -> dict | None:
    """COBOL line coverage of several streams together (union of covered lines)."""
    records = [r for r in records if r]
    if not records:
        return None
    covered: set[int] = set()
    executable: set[int] | None = set()
    for r in records:
        covered |= set(r.get("covered_lines") or [])
        if r.get("executable_lines") is None:
            executable = None
        elif executable is not None:
            executable |= set(r["executable_lines"])
    out = {"mode": records[0].get("mode"), "runs": sum(r.get("runs") or 0 for r in records),
           "lines_covered": len(covered),
           "lines_executable": None if executable is None else len(executable),
           "line_percent": None, "missed_lines": None}
    if executable:
        out["line_percent"] = round(100.0 * len(covered & executable) / len(executable), 2)
        out["missed_lines"] = sorted(executable - covered)
    return out


def _generate(strategy: str, budget: int, seed: int, spec, samples: list, probe):
    """The cases of one stream, exactly as the protocol fixes them, and the
    coverage record when the probe measured it as a side effect."""
    dt = difftest()
    if strategy == "samples":
        return list(samples), None
    if strategy == "random":        # default settings: well-formed input only
        return list(dt.generate("random", spec, budget, seed, samples=samples,
                                malformed_rate=0.0, literal_rate=0.0)), None
    if strategy == "hrandom":       # suite H
        return list(dt.generate("random", spec, budget, seed, samples=samples,
                                malformed_rate=H_MALFORMED_RATE, literal_rate=0.0,
                                id_prefix="hrand")), None
    if strategy == "boundary":
        return list(dt.generate("boundary", spec, budget, seed, samples=samples)), None
    if strategy == "coverage":
        if probe is None:
            raise EvalSetupError("the coverage strategy needs the COBOL coverage probe")
        probe.reset()
        cases = list(dt.generate("coverage", spec, budget, seed, feedback=probe.signature,
                                 samples=samples))
        return cases, _coverage_record(probe.line_coverage())
    raise EvalSetupError(f"unknown strategy {strategy!r}")


def load_stream(directory: str, strategy: str, budget: int, seed: int,
                expect: dict | None = None) -> Stream | None:
    """The cached stream, or None when it is absent, incomplete or was built from
    different inputs (``expect``: meta keys that must match)."""
    dt = difftest()
    stem = os.path.join(directory, stream_stem(strategy, budget, seed))
    paths = (stem + ".jsonl", stem + ".ref.jsonl.gz", stem + ".meta.json")
    if not all(os.path.isfile(p) for p in paths):
        return None
    try:
        meta = read_json(paths[2])
        for k, v in (expect or {}).items():
            if meta.get(k) != v:
                return None
        cases = dt.load_cases(paths[0])
        if cases_digest(cases) != meta.get("cases_sha256"):
            return None
        with gzip.open(paths[1], "rt", encoding="ascii") as fh:
            pairs = [obs_from_json(line) for line in fh if line.strip()]
    except (OSError, ValueError, KeyError, EOFError):
        return None
    if [i for i, _ in pairs] != [c.id for c in cases]:
        return None
    return Stream(strategy, budget, seed, cases, [o for _, o in pairs], meta, paths[0])


def save_stream(directory: str, stream: Stream) -> None:
    dt = difftest()
    os.makedirs(directory, exist_ok=True)
    stem = os.path.join(directory, stream_stem(stream.strategy, stream.budget, stream.seed))
    tmp = f"{stem}.tmp{os.getpid()}"
    dt.save_cases(stream.cases, tmp)
    os.replace(tmp, stem + ".jsonl")
    with gzip.open(tmp, "wt", encoding="ascii") as fh:
        for c, o in zip(stream.cases, stream.refs):
            fh.write(obs_to_json(c.id, o) + "\n")
    os.replace(tmp, stem + ".ref.jsonl.gz")
    write_json(stem + ".meta.json", stream.meta)      # written last: marks the stream complete
    stream.path = stem + ".jsonl"


def build_streams(prog: Program, wanted: list[tuple[str, int, int]], *, cache_root: str | None = None,
                  ref_jobs: int = 1, timeout: float | None = None, say=log) -> dict[tuple, Stream]:
    """Load or build the streams ``(strategy, budget, seed)`` of one program.

    A stream is rebuilt when the COBOL source, the difftest package or the
    samples changed since it was cached."""
    dt = difftest()
    ensure_cache_ignored()
    directory = stream_dir(prog, cache_root)
    samples = dt.load_samples(prog.directory)
    expect = {"suite_format": SUITE_FORMAT, "cobol_sha256": sha256_file(prog.cobol),
              "difftest_sha256": _difftest_digest(), "samples_sha256": cases_digest(samples),
              "timeout": timeout}
    out: dict[tuple, Stream] = {}
    with locked(directory):
        todo = []
        for key in wanted:
            s = load_stream(directory, *key, expect=expect)
            if s is None:
                todo.append(key)
            else:
                out[key] = s
        if not todo:
            return out
        kw = {} if timeout is None else {"timeout": timeout}
        spec = dt.extract_input_spec(prog.cobol)
        reference = dt.CobolTarget(prog.cobol, jobs=ref_jobs, **kw)
        probe = None
        try:
            reference.prepare()
            try:
                probe = dt.CobolCoverageProbe(prog.cobol, **kw).prepare()
            except dt.TargetSetupError as e:
                if any(k[0] == "coverage" for k in todo):
                    raise EvalSetupError(f"{prog.name}: coverage probe unavailable: {e}") from e
                say(f"{prog.name}: coverage probe unavailable ({e}); COBOL coverage not recorded")
            for strategy, budget, seed in todo:
                t0 = time.perf_counter()
                cases, cov = _generate(strategy, budget, seed, spec, samples, probe)
                t1 = time.perf_counter()
                refs = reference.run_many(cases)
                t2 = time.perf_counter()
                if cov is None and probe is not None and cases:
                    cov = _coverage_record(probe.measure(cases))
                meta = dict(expect)
                meta.update({"program": prog.name, "set": prog.set, "strategy": strategy,
                             "budget": budget, "seed": seed, "cases": len(cases),
                             "cases_sha256": cases_digest(cases),
                             "cobc": dt.targets.cobc_version(),
                             "probe": getattr(probe, "mode", None),
                             "inputspec_warnings": list(getattr(spec, "warnings", []) or []),
                             "coverage": cov,
                             "generation_seconds": round(t1 - t0, 3),
                             "reference_seconds": round(t2 - t1, 3),
                             "coverage_measure_seconds": round(time.perf_counter() - t2, 3)})
                s = Stream(strategy, budget, seed, cases, refs, meta)
                save_stream(directory, s)
                out[(strategy, budget, seed)] = s
                say(f"{prog.name}: built {stream_stem(strategy, budget, seed)}: {len(cases)} cases, "
                    f"{s.comparable()} comparable ({time.perf_counter() - t0:.1f}s)")
        finally:
            reference.close()
            if probe is not None:
                probe.close()
    return out


def v_keys(budget: int, seed: int) -> list[tuple[str, int, int]]:
    """Suite V = shipped samples + random + boundary + coverage (PROTOCOL)."""
    return [("samples", 0, 0)] + [(s, budget, seed) for s in GENERATED]


def h_key(budget: int, seed: int) -> tuple[str, int, int]:
    return ("hrandom", budget, seed)


def suite_digest(streams: list[Stream]) -> str:
    h = hashlib.sha256()
    for s in streams:
        h.update(f"{s.strategy}:{s.meta.get('cases_sha256')}\n".encode())
    return h.hexdigest()


class CachedReference:
    """The reference target answering from cached observations.

    The COBOL program is deterministic (DESIGN contract 1), so its observation
    of a cached case is replayed instead of recomputed.  Inputs that are not in
    the cache (the minimizer's trial inputs) run on the real binary."""

    name = "cobol"

    def __init__(self, cobol_path: str, streams: list[Stream], timeout: float | None = None) -> None:
        self._known = {}
        for s in streams:
            for c, o in zip(s.cases, s.refs):
                self._known[case_key(c)] = o
        self._cobol = cobol_path
        self._timeout = timeout
        self._live = None
        self.live_runs = 0

    def prepare(self):
        return self

    def run(self, case):
        hit = self._known.get(case_key(case))
        if hit is not None:
            return hit
        if self._live is None:
            kw = {} if self._timeout is None else {"timeout": self._timeout}
            self._live = difftest().CobolTarget(self._cobol, **kw).prepare()
        self.live_runs += 1
        return self._live.run(case)

    def run_many(self, cases):
        return [self.run(c) for c in cases]

    def close(self) -> None:
        if self._live is not None:
            self._live.close()
            self._live = None

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# --------------------------------------------------------------------------
# metric 1: classification (pure)
# --------------------------------------------------------------------------
STATUSES = ("verified", "different", "build-failed", "unsupported", "not-compared")


def classify(problem: str | None, compared: int | None, different: int | None) -> str:
    """PROTOCOL 指標 1: verified <=> translation and build succeeded, at least
    one comparable case in V, and zero differences."""
    if problem is not None:
        if problem not in ("unsupported", "build-failed"):
            raise ValueError(f"unknown problem {problem!r}")
        return problem
    if not compared:
        return "not-compared"
    return "verified" if different == 0 else "different"


def report_counts(report) -> dict:
    """The counting part of a DiffReport."""
    return {"total": report.total, "compared": report.compared, "equal": report.equal,
            "different": report.different, "reference_error": report.reference_error,
            "reference_timeout": report.reference_timeout,
            "candidate_error": report.candidate_error,
            "candidate_timeout": report.candidate_timeout,
            "by_origin": report.by_origin, "channels": report.channels}


def ratio(n: int, d: int) -> dict:
    return {"n": n, "d": d, "rate": None if not d else round(n / d, 4)}
