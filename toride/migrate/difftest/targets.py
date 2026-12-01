"""Execution targets: run one program on one test case, observe what it did.

Every run happens in a fresh temporary working directory populated with the
case's input files.  "Files written" are the files that exist afterwards and
are new or whose content differs from the input.

Targets
    CobolTarget    original program, compiled once by ``cobc -x`` (cached)
    PythonTarget   contract-3 module, executed by a fork server (``_pyworker``)
    JavaTarget     contract-3 class, executed by one JVM batch driver
    CommandTarget  any executable using the stdin / stdout / cwd convention
"""
from __future__ import annotations

import hashlib
import itertools
import os
import pickle
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable, Sequence

from .testcase import Observation, TestCase, check_file_name

DEFAULT_TIMEOUT = 5.0
DEFAULT_MAX_OUTPUT = 16 << 20   # bytes of stdout (and of any single file) per case
_HERE = os.path.dirname(os.path.abspath(__file__))


class TargetSetupError(RuntimeError):
    """The target could not be prepared (missing tool, compile error, ...)."""


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def default_cache_dir() -> str:
    d = os.environ.get("TORIDE_CACHE_DIR")
    if not d:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
        d = os.path.join(base, "toride", "difftest")
    os.makedirs(d, exist_ok=True)
    return d


def _tmp_root() -> str | None:
    d = os.environ.get("TORIDE_TMPDIR")
    if d:
        os.makedirs(d, exist_ok=True)
        return d
    if os.path.isdir("/dev/shm") and os.access("/dev/shm", os.W_OK | os.X_OK):
        return "/dev/shm"   # tmpfs: per-case directories cost almost nothing
    return None


def populate_workdir(workdir: str, case: TestCase) -> None:
    for name, data in case.files.items():
        check_file_name(name)
        path = os.path.join(workdir, name)
        parent = os.path.dirname(path)
        if parent != workdir:
            os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)


def collect_written(workdir: str, case: TestCase, max_bytes: int = DEFAULT_MAX_OUTPUT) -> dict[str, bytes]:
    """Files created or modified in ``workdir`` (relative name -> bytes)."""
    written: dict[str, bytes] = {}
    for root, _dirs, names in os.walk(workdir):
        for n in names:
            path = os.path.join(root, n)
            rel = os.path.relpath(path, workdir).replace(os.sep, "/")
            try:
                with open(path, "rb") as fh:
                    data = fh.read(max_bytes + 1)
            except OSError:
                continue
            if case.files.get(rel) != data:
                written[rel] = data
    return written


def _tail(data: bytes, n: int = 2000) -> str:
    return data[-n:].decode("utf-8", "replace")


def _clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for the program under test: no COBOL runtime overrides leak in."""
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("COB_") or k.startswith("GCOV_"))}
    if extra:
        env.update(extra)
    return env


def run_process(argv: Sequence[str], case: TestCase, workdir: str, iodir: str, *,
                timeout: float, env: dict[str, str] | None = None,
                max_output: int = DEFAULT_MAX_OUTPUT) -> Observation:
    """Run ``argv`` in ``workdir`` with the case's stdin; never raises for program faults."""
    in_path = os.path.join(iodir, "stdin")
    out_path = os.path.join(iodir, "stdout")
    err_path = os.path.join(iodir, "stderr")
    with open(in_path, "wb") as fh:
        fh.write(case.stdin)
    t0 = time.perf_counter()
    timed_out = False
    error = None
    rc: int | None = None
    with open(in_path, "rb") as fin, open(out_path, "wb") as fout, open(err_path, "wb") as ferr:
        try:
            proc = subprocess.Popen(argv, stdin=fin, stdout=fout, stderr=ferr, cwd=workdir,
                                    env=env, start_new_session=True)
        except OSError as e:
            return Observation(error=f"cannot execute {argv[0]}: {e}")
        try:  # cap runaway output (stdout is a file, so RLIMIT_FSIZE applies to it too)
            import resource
            resource.prlimit(proc.pid, resource.RLIMIT_FSIZE, (max_output, max_output))
        except Exception:  # noqa: BLE001 - best effort, not available everywhere
            pass
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            proc.wait()
    duration = time.perf_counter() - t0
    with open(out_path, "rb") as fh:
        stdout = fh.read(max_output + 1)
    with open(err_path, "rb") as fh:
        stderr = fh.read()
    if not timed_out and rc is not None and rc < 0:
        error = f"killed by signal {-rc}"
        if -rc == getattr(signal, "SIGXFSZ", -1):
            error = f"output limit of {max_output} bytes exceeded (SIGXFSZ)"
    return Observation(
        stdout=stdout, exit_code=None if timed_out else rc,
        files={} if timed_out else collect_written(workdir, case, max_output),
        timed_out=timed_out, stderr_tail=_tail(stderr), error=error, duration=duration)


# --------------------------------------------------------------------------
# base class
# --------------------------------------------------------------------------
class Target:
    """A runnable program.  ``prepare()`` once, then ``run(case)`` many times."""

    name = "target"
    parallel_safe = False   # may run() be called from several threads at once?

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT, max_output: int = DEFAULT_MAX_OUTPUT,
                 jobs: int = 1) -> None:
        self.timeout = float(timeout)
        self.max_output = int(max_output)
        self.jobs = max(1, int(jobs))
        self._prepared = False
        self._base: str | None = None
        self._seq = itertools.count(1)

    # -- lifecycle ----------------------------------------------------------
    def prepare(self) -> "Target":
        if not self._prepared:
            self._base = tempfile.mkdtemp(prefix="toride-dt-", dir=_tmp_root())
            self._prepare()
            self._prepared = True
        return self

    def close(self) -> None:
        try:
            self._close()
        finally:
            if self._base:
                shutil.rmtree(self._base, ignore_errors=True)
            self._base = None
            self._prepared = False

    def __enter__(self) -> "Target":
        return self.prepare()

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:  # last resort; close() is the real API
        try:
            self.close()
        except Exception:  # noqa: BLE001
            pass

    # -- running ------------------------------------------------------------
    def run(self, case: TestCase) -> Observation:
        self.prepare()
        casedir = os.path.join(self._base, f"c{next(self._seq)}")
        workdir = os.path.join(casedir, "work")
        iodir = os.path.join(casedir, "io")
        os.makedirs(workdir)
        os.mkdir(iodir)
        try:
            populate_workdir(workdir, case)
            return self._run(case, workdir, iodir)
        finally:
            shutil.rmtree(casedir, ignore_errors=True)

    def run_many(self, cases: Iterable[TestCase]) -> list[Observation]:
        """Observations in the order of ``cases``."""
        cases = list(cases)
        self.prepare()
        if self.jobs > 1 and self.parallel_safe and len(cases) > 1:
            with ThreadPoolExecutor(max_workers=self.jobs) as pool:
                return list(pool.map(self.run, cases))
        return [self.run(c) for c in cases]

    # -- to implement ---------------------------------------------------------
    def _prepare(self) -> None:
        pass

    def _close(self) -> None:
        pass

    def _run(self, case: TestCase, workdir: str, iodir: str) -> Observation:
        raise NotImplementedError


# --------------------------------------------------------------------------
# generic command
# --------------------------------------------------------------------------
class CommandTarget(Target):
    """Any executable: stdin = case stdin, cwd = work dir, stdout/exit code observed.

    Relative paths in ``argv`` are resolved against the directory the target was
    created in, because the program itself runs inside a temporary directory.
    """

    name = "command"
    parallel_safe = True

    def __init__(self, argv: Sequence[str], *, env: dict[str, str] | None = None, **kw) -> None:
        super().__init__(**kw)
        if isinstance(argv, str) or not argv:
            raise TargetSetupError("CommandTarget needs a non-empty argv list")
        self.argv = [str(a) for a in argv]
        self.env = env

    def _prepare(self) -> None:
        exe = self.argv[0]
        if os.sep in exe or os.path.exists(exe):
            exe = os.path.abspath(exe)
            if not os.path.exists(exe):
                raise TargetSetupError(f"command not found: {self.argv[0]}")
        elif shutil.which(exe) is None:
            raise TargetSetupError(f"command not found: {exe}")
        else:
            exe = shutil.which(exe)
        self._argv = [exe] + [os.path.abspath(a) if os.path.exists(a) else a for a in self.argv[1:]]
        self._env = _clean_env(self.env)

    def _run(self, case: TestCase, workdir: str, iodir: str) -> Observation:
        return run_process(self._argv, case, workdir, iodir, timeout=self.timeout,
                           env=self._env, max_output=self.max_output)


# --------------------------------------------------------------------------
# COBOL (the reference)
# --------------------------------------------------------------------------
def cobc_available() -> bool:
    return shutil.which("cobc") is not None


_COBC_VERSION: str | None = None


def cobc_version() -> str:
    global _COBC_VERSION
    if _COBC_VERSION is None:
        try:
            out = subprocess.run(["cobc", "--version"], capture_output=True, text=True, timeout=30).stdout
            _COBC_VERSION = out.splitlines()[0].strip() if out else "unknown"
        except (OSError, subprocess.SubprocessError, IndexError):
            _COBC_VERSION = "unknown"
    return _COBC_VERSION


def compile_cobol(source_path: str | os.PathLike, *, cache_dir: str | None = None,
                  flags: Sequence[str] = (), variant: str = "plain",
                  keep: Sequence[str] = ()) -> str:
    """Compile with ``cobc -x`` once; returns the directory holding ``prog``.

    The result is cached under ``cache_dir`` by a hash of the source bytes, the
    compiler version and the flags, so repeated runs do not recompile.  ``keep``
    lists extra build products (glob suffixes such as ``.gcno``) to keep.
    """
    if not cobc_available():
        raise TargetSetupError("cobc (GnuCOBOL) not found on PATH")
    source_path = os.path.abspath(os.fspath(source_path))
    try:
        with open(source_path, "rb") as fh:
            src = fh.read()
    except OSError as e:
        raise TargetSetupError(f"cannot read COBOL source: {e}") from e
    h = hashlib.sha256()
    for part in (src, cobc_version().encode(), repr(list(flags)).encode(), variant.encode()):
        h.update(part)
        h.update(b"\0")
    cache_dir = cache_dir or default_cache_dir()
    final = os.path.join(cache_dir, f"cob-{variant}-{h.hexdigest()[:24]}")
    if os.path.exists(os.path.join(final, "prog")):
        return final
    os.makedirs(cache_dir, exist_ok=True)
    build = tempfile.mkdtemp(prefix="build-", dir=cache_dir)
    try:
        # The source is copied under a fixed name so that build products
        # (prog.c, prog.gcno, ...) have predictable names.
        ext = os.path.splitext(source_path)[1] or ".cob"
        local = os.path.join(build, "prog" + ext)
        shutil.copyfile(source_path, local)
        cmd = ["cobc", "-x", *flags, "-o", "prog", "prog" + ext]
        try:
            res = subprocess.run(cmd, cwd=build, capture_output=True, text=True, timeout=300,
                                 env=_clean_env())
        except subprocess.TimeoutExpired as e:
            raise TargetSetupError("cobc timed out") from e
        if res.returncode != 0 or not os.path.exists(os.path.join(build, "prog")):
            raise TargetSetupError(
                f"cobc failed for {source_path} (exit {res.returncode}):\n{res.stderr[-4000:]}")
        for n in os.listdir(build):  # drop bulky intermediates we do not need
            if n in ("prog", "prog" + ext) or any(n.endswith(s) for s in keep):
                continue
            p = os.path.join(build, n)
            if os.path.isfile(p):
                os.unlink(p)
        try:
            os.rename(build, final)
        except OSError:  # another process won the race
            if not os.path.exists(os.path.join(final, "prog")):
                raise
    finally:
        shutil.rmtree(build, ignore_errors=True)
    return final


def flag_runtime_abort(obs: Observation) -> Observation:
    """Mark runs that the GnuCOBOL runtime aborted from its signal handler.

    Example: a 0x03 byte read by ACCEPT makes libcob raise SIGINT.  How much
    buffered output survives then depends on what stdout is connected to, so
    such a run is not a usable reference; the engine counts it as
    ``reference_error`` instead of comparing it.
    """
    if obs.error is None and "caught signal" in obs.stderr_tail:
        line = next((l for l in obs.stderr_tail.splitlines() if "caught signal" in l), "")
        obs.error = f"COBOL runtime aborted: {line.strip()}"
    return obs


class CobolTarget(Target):
    """The original COBOL program: compiled once by ``cobc -x``, one process per case."""

    name = "cobol"
    parallel_safe = True

    def __init__(self, source_path: str | os.PathLike, *, cache_dir: str | None = None,
                 cobc_flags: Sequence[str] = (), **kw) -> None:
        super().__init__(**kw)
        self.source_path = os.path.abspath(os.fspath(source_path))
        self.cache_dir = cache_dir
        self.cobc_flags = tuple(cobc_flags)
        self.binary: str | None = None

    def _prepare(self) -> None:
        self.binary = os.path.join(
            compile_cobol(self.source_path, cache_dir=self.cache_dir, flags=self.cobc_flags), "prog")
        self._env = _clean_env()

    def _run(self, case: TestCase, workdir: str, iodir: str) -> Observation:
        obs = run_process([self.binary], case, workdir, iodir, timeout=self.timeout,
                          env=self._env, max_output=self.max_output)
        return flag_runtime_abort(obs)


# --------------------------------------------------------------------------
# framed pipe protocol shared by the Python and Java workers
# --------------------------------------------------------------------------
class _WorkerGone(Exception):
    pass


class _WorkerTimeout(Exception):
    pass


def _read_exact(fd: int, n: int, deadline: float | None) -> bytes:
    chunks = []
    while n > 0:
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                raise _WorkerTimeout
            ready, _, _ = select.select([fd], [], [], left)
            if not ready:
                raise _WorkerTimeout
        b = os.read(fd, min(n, 1 << 20))
        if not b:
            raise _WorkerGone
        chunks.append(b)
        n -= len(b)
    return b"".join(chunks)


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    try:
        while view:
            n = os.write(fd, view)
            view = view[n:]
    except (BrokenPipeError, OSError) as e:
        raise _WorkerGone from e


def _kill(proc: subprocess.Popen | None) -> int | None:
    if proc is None:
        return None
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass
    for f in (proc.stdin, proc.stdout):
        try:
            if f:
                f.close()
        except OSError:
            pass
    try:
        return proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        return None


# --------------------------------------------------------------------------
# Python (contract 3)
# --------------------------------------------------------------------------
class PythonTarget(Target):
    """A contract-3 Python module: ``run(stdin, stdout, workdir) -> int``.

    A persistent fork server compiles the module once and runs every case in a
    freshly forked child with a brand-new module namespace, so no state survives
    from one case to the next.  ``sys.exit`` and exceptions are recorded, not
    fatal.  With ``coverage=True`` each observation carries
    ``coverage = {"lines": [...], "arcs": [...]}`` for the module's own code.
    """

    name = "python"

    def __init__(self, module_path: str | os.PathLike, *, coverage: bool = False,
                 python: str | None = None, extra_sys_path: Sequence[str] = (), **kw) -> None:
        super().__init__(**kw)
        self.module_path = os.path.abspath(os.fspath(module_path))
        self.coverage = coverage
        self.python = python or sys.executable
        self.extra_sys_path = [os.path.abspath(p) for p in extra_sys_path]
        self._proc: subprocess.Popen | None = None
        self.restarts = 0

    def _prepare(self) -> None:
        if not hasattr(os, "fork"):
            raise TargetSetupError("PythonTarget needs os.fork (POSIX)")
        if not os.path.isfile(self.module_path):
            raise TargetSetupError(f"Python module not found: {self.module_path}")
        self._start()

    def _start(self) -> None:
        env = _clean_env()
        # The target may import toride's runtime library: make the parent's
        # import path visible to the worker.
        paths = self.extra_sys_path + [p for p in sys.path if p]
        env["PYTHONPATH"] = os.pathsep.join(paths)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        self._proc = subprocess.Popen(
            [self.python, os.path.join(_HERE, "_pyworker.py"), self.module_path],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, start_new_session=True, bufsize=0)
        try:
            hello = self._recv(time.monotonic() + 60)
        except (_WorkerGone, _WorkerTimeout) as e:
            _kill(self._proc)
            self._proc = None
            raise TargetSetupError("Python worker failed to start") from e
        if not hello.get("ready"):
            raise TargetSetupError("Python worker handshake failed")

    def _recv(self, deadline: float) -> dict:
        fd = self._proc.stdout.fileno()
        (n,) = struct.unpack(">I", _read_exact(fd, 4, deadline))
        return pickle.loads(_read_exact(fd, n, deadline))

    def _send(self, obj: dict) -> None:
        data = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
        _write_all(self._proc.stdin.fileno(), struct.pack(">I", len(data)) + data)

    def _restart(self) -> None:
        _kill(self._proc)
        self._proc = None
        self.restarts += 1
        self._start()

    def _close(self) -> None:
        if self._proc is not None:
            try:
                self._send({"op": "quit"})
            except _WorkerGone:
                pass
            _kill(self._proc)
            self._proc = None

    def _run(self, case: TestCase, workdir: str, iodir: str) -> Observation:
        if self._proc is None or self._proc.poll() is not None:
            self._restart()
        t0 = time.perf_counter()
        req = {"op": "run", "stdin": bytes(case.stdin), "workdir": workdir,
               "timeout": self.timeout, "coverage": self.coverage, "max_output": self.max_output}
        try:
            self._send(req)
            # the server enforces the timeout itself; the extra margin only
            # covers a server that is stuck for some other reason
            resp = self._recv(time.monotonic() + self.timeout + 10.0)
        except _WorkerTimeout:
            self._restart()
            return Observation(timed_out=True, duration=time.perf_counter() - t0,
                               error="Python worker unresponsive (restarted)")
        except _WorkerGone:
            self._restart()
            return Observation(error="Python worker died (restarted)",
                               duration=time.perf_counter() - t0)
        timed_out = bool(resp.get("timed_out"))
        return Observation(
            stdout=resp.get("stdout", b""), exit_code=resp.get("exit_code"),
            files={} if timed_out else collect_written(workdir, case, self.max_output),
            timed_out=timed_out, stderr_tail=resp.get("stderr", ""), error=resp.get("error"),
            duration=time.perf_counter() - t0, coverage=resp.get("coverage"))

    def coverage_signature(self, case: TestCase) -> frozenset | None:
        """Python-side feedback signal for the coverage-guided generator."""
        old, self.coverage = self.coverage, True
        try:
            obs = self.run(case)
        finally:
            self.coverage = old
        if obs.timed_out or not obs.coverage:
            return None
        return frozenset(("py", a, b) for a, b in obs.coverage["arcs"])


# --------------------------------------------------------------------------
# Java (contract 3)
# --------------------------------------------------------------------------
def javac_available() -> bool:
    return shutil.which("javac") is not None and shutil.which("java") is not None


def _javac(sources: list[str], out_dir: str, classpath: Sequence[str] = ()) -> None:
    cmd = ["javac", "-nowarn", "-encoding", "UTF-8", "-d", out_dir]
    if classpath:
        cmd += ["-cp", os.pathsep.join(classpath)]
    try:
        res = subprocess.run(cmd + sources, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as e:
        raise TargetSetupError("javac timed out") from e
    if res.returncode != 0:
        raise TargetSetupError(f"javac failed (exit {res.returncode}):\n{res.stderr[-4000:]}")


def _compile_java_cached(sources: list[str], tag: str, cache_dir: str | None,
                         classpath: Sequence[str] = ()) -> str:
    if not javac_available():
        raise TargetSetupError("javac/java (JDK) not found on PATH")
    h = hashlib.sha256()
    for path in sorted(sources):
        h.update(os.path.basename(path).encode() + b"\0")
        with open(path, "rb") as fh:
            h.update(fh.read())
        h.update(b"\0")
    h.update(repr(list(classpath)).encode())
    cache_dir = cache_dir or default_cache_dir()
    final = os.path.join(cache_dir, f"java-{tag}-{h.hexdigest()[:24]}")
    if os.path.isdir(final):
        return final
    os.makedirs(cache_dir, exist_ok=True)
    build = tempfile.mkdtemp(prefix="jbuild-", dir=cache_dir)
    try:
        _javac(sources, build, classpath)
        try:
            os.rename(build, final)
        except OSError:
            if not os.path.isdir(final):
                raise
    finally:
        shutil.rmtree(build, ignore_errors=True)
    return final


class JavaTarget(Target):
    """A contract-3 Java program: ``static int run(InputStream, PrintStream, Path)``.

    All ``*.java`` files under ``source_dir`` are compiled once (cached).  One
    JVM runs ``TorideBatchDriver``, which loads the program through a new class
    loader for every case.  A hung case, or a program that calls
    ``System.exit`` inside ``run``, costs one JVM restart and is recorded.
    """

    name = "java"

    def __init__(self, source_dir: str | os.PathLike, main_class: str = "Main", *,
                 cache_dir: str | None = None, classpath: Sequence[str] = (),
                 jvm_args: Sequence[str] = ("-Xss4m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1"),
                 **kw) -> None:
        super().__init__(**kw)
        self.source_dir = os.path.abspath(os.fspath(source_dir))
        self.main_class = main_class
        self.cache_dir = cache_dir
        self.classpath = [os.path.abspath(p) for p in classpath]
        self.jvm_args = list(jvm_args)
        self._proc: subprocess.Popen | None = None
        self.restarts = 0

    def _prepare(self) -> None:
        sources = []
        for root, _d, names in os.walk(self.source_dir):
            sources += [os.path.join(root, n) for n in names if n.endswith(".java")]
        if not sources:
            raise TargetSetupError(f"no .java files under {self.source_dir}")
        self._classes = _compile_java_cached(sources, "prog", self.cache_dir, self.classpath)
        self._driver = _compile_java_cached(
            [os.path.join(_HERE, "java", "TorideBatchDriver.java")], "driver", self.cache_dir)
        self._start()

    def _start(self) -> None:
        cp = os.pathsep.join([self._classes] + self.classpath)
        env = _clean_env()
        env.pop("JAVA_TOOL_OPTIONS", None)   # proxy settings etc. are irrelevant here
        self._proc = subprocess.Popen(
            ["java", *self.jvm_args, "-cp", self._driver, "TorideBatchDriver", cp, self.main_class],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, start_new_session=True, bufsize=0)
        try:
            magic = _read_exact(self._proc.stdout.fileno(), 4, time.monotonic() + 60)
        except (_WorkerGone, _WorkerTimeout) as e:
            _kill(self._proc)
            self._proc = None
            raise TargetSetupError("JVM batch driver failed to start") from e
        if magic != b"TORI":
            _kill(self._proc)
            self._proc = None
            raise TargetSetupError("JVM batch driver handshake failed")

    def _restart(self) -> int | None:
        rc = _kill(self._proc)
        self._proc = None
        self.restarts += 1
        self._start()
        return rc

    def _close(self) -> None:
        if self._proc is not None:
            try:
                _write_all(self._proc.stdin.fileno(), struct.pack(">i", -1))
            except _WorkerGone:
                pass
            _kill(self._proc)
            self._proc = None

    def _run(self, case: TestCase, workdir: str, iodir: str) -> Observation:
        if self._proc is None or self._proc.poll() is not None:
            self._restart()
        t0 = time.perf_counter()
        wd = workdir.encode("utf-8")
        req = b"".join([
            struct.pack(">i", len(case.stdin)), bytes(case.stdin),
            struct.pack(">i", len(wd)), wd,
            struct.pack(">q", int(self.timeout * 1000)), struct.pack(">i", min(self.max_output, 2**31 - 1)),
        ])
        fd = self._proc.stdout.fileno()
        deadline = time.monotonic() + self.timeout + 10.0
        try:
            _write_all(self._proc.stdin.fileno(), req)
            status, exit_code, out_len = struct.unpack(">bii", _read_exact(fd, 9, deadline))
            stdout = _read_exact(fd, out_len, deadline)
            (msg_len,) = struct.unpack(">i", _read_exact(fd, 4, deadline))
            message = _read_exact(fd, msg_len, deadline).decode("utf-8", "replace")
        except _WorkerTimeout:
            self._restart()
            return Observation(timed_out=True, duration=time.perf_counter() - t0,
                               error="JVM unresponsive (restarted)")
        except _WorkerGone:
            try:
                rc = self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                rc = None
            self._restart()
            return Observation(
                exit_code=rc, duration=time.perf_counter() - t0,
                files=collect_written(workdir, case, self.max_output),
                error=f"JVM exited with status {rc} during the case (System.exit inside run()?)")
        duration = time.perf_counter() - t0
        if status == 2:   # the driver halted itself; start a fresh JVM lazily
            _kill(self._proc)
            self._proc = None        # the next case calls _restart()
            return Observation(timed_out=True, duration=duration)
        error = None
        if status == 1:
            first = message.strip().splitlines()[0] if message.strip() else "exception"
            error = f"uncaught exception: {first}"
        return Observation(stdout=stdout, exit_code=exit_code,
                           files=collect_written(workdir, case, self.max_output),
                           stderr_tail=message[-2000:], error=error, duration=duration)
