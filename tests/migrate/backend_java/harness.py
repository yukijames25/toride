"""Shared helpers for the Java back-end tests: build, batch-run, compare."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
DEV = os.path.join(ROOT, "eval", "corpus", "dev")

HAVE_COBC = shutil.which("cobc") is not None
HAVE_JAVA = shutil.which("javac") is not None and shutil.which("java") is not None

_ENV = dict(os.environ)
_ENV.pop("JAVA_TOOL_OPTIONS", None)
_ENV.pop("_JAVA_OPTIONS", None)
_JVM = ["-Xshare:auto", "-XX:TieredStopAtLevel=1", "-Xss16m"]


def dev_programs():
    return sorted(d for d in os.listdir(DEV) if os.path.isfile(os.path.join(DEV, d, d + ".cob")))


def sample_cases(name):
    base = os.path.join(DEV, name)
    out = [os.path.join(base, "sample")]
    extra = os.path.join(base, "samples_extra")
    if os.path.isdir(extra):
        out += [os.path.join(extra, d) for d in sorted(os.listdir(extra))]
    return [c for c in out if os.path.isfile(os.path.join(c, "stdin.txt"))]


def javac(out_dir, sources):
    r = subprocess.run(["javac", "-nowarn", "-d", out_dir] + sources, capture_output=True, text=True, env=_ENV)
    if r.returncode != 0:
        raise RuntimeError("javac failed:\n" + r.stdout + r.stderr)


_driver_dir = None


def driver_dir():
    global _driver_dir
    if _driver_dir is None:
        _driver_dir = tempfile.mkdtemp(prefix="toribatch-")
        javac(_driver_dir, [os.path.join(HERE, "ToriBatch.java")])
    return _driver_dir


def translate(cob_path, out_dir):
    """COBOL -> Java -> classes in out_dir. Returns out_dir."""
    from toride.migrate.backends.java import translate_file
    main = translate_file(cob_path, out_dir)
    javac(out_dir, [main, os.path.join(out_dir, "TorideRt.java")])
    return out_dir


def build_cobol(cob_path, out_dir):
    exe = os.path.join(out_dir, "prog")
    r = subprocess.run(["cobc", "-x", "-o", exe, cob_path], capture_output=True, text=True, cwd=out_dir)
    if r.returncode != 0:
        raise RuntimeError("cobc failed:\n" + r.stderr)
    return exe


def snapshot(d):
    out = {}
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                out[n] = f.read()
    return out


def run_cobol(exe, stdin: bytes, files: dict, timeout=20):
    """Run the cobc binary in a fresh directory. Returns (stdout, rc, files_after)."""
    with tempfile.TemporaryDirectory(prefix="toricob-") as w:
        for n, data in files.items():
            with open(os.path.join(w, n), "wb") as f:
                f.write(data)
        r = subprocess.run([exe], input=stdin, capture_output=True, cwd=w, timeout=timeout)
        return r.stdout, r.returncode, snapshot(w)


def run_java_batch(class_dir, cases, timeout=600):
    """cases: list of (stdin_bytes, files_dict). Returns list of (stdout, rc_text, files_after)."""
    with tempfile.TemporaryDirectory(prefix="torijava-") as tmp:
        lines = []
        for i, (stdin, files) in enumerate(cases):
            w = os.path.join(tmp, "w%d" % i)
            os.mkdir(w)
            for n, data in files.items():
                with open(os.path.join(w, n), "wb") as f:
                    f.write(data)
            sp = os.path.join(tmp, "in%d" % i)
            with open(sp, "wb") as f:
                f.write(stdin)
            lines.append("\t".join([class_dir, sp, w, os.path.join(tmp, "o%d" % i)]))
        man = os.path.join(tmp, "manifest")
        with open(man, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        r = subprocess.run(["java"] + _JVM + ["-cp", driver_dir(), "ToriBatch", man],
                           capture_output=True, env=_ENV, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError("batch JVM failed: " + r.stderr.decode("utf-8", "replace")[-2000:])
        out = []
        for i in range(len(cases)):
            with open(os.path.join(tmp, "o%d.stdout" % i), "rb") as f:
                so = f.read()
            with open(os.path.join(tmp, "o%d.rc" % i), "r", encoding="utf-8") as f:
                rc = f.read()
            out.append((so, rc, snapshot(os.path.join(tmp, "w%d" % i))))
        return out


def load_case(case_dir):
    with open(os.path.join(case_dir, "stdin.txt"), "rb") as f:
        stdin = f.read()
    files = snapshot(os.path.join(case_dir, "files")) if os.path.isdir(os.path.join(case_dir, "files")) else {}
    with open(os.path.join(case_dir, "expected.stdout"), "rb") as f:
        exp_out = f.read()
    with open(os.path.join(case_dir, "expected.rc")) as f:
        exp_rc = f.read().strip()
    ef = os.path.join(case_dir, "expected.files")
    exp_files = snapshot(ef) if os.path.isdir(ef) else {}
    return stdin, files, exp_out, exp_rc, exp_files


def changed_files(before: dict, after: dict) -> dict:
    return {n: d for n, d in after.items() if before.get(n) != d}
