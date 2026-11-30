"""Shared helpers for the Python back-end tests (uniquely named: tests dirs are not packages)."""
import atexit
import glob
import importlib.util
import io
import os
import random
import shutil
import subprocess
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DEV = os.path.join(REPO, "eval", "corpus", "dev")

from toride.migrate.backends.python import generate, translate_file  # noqa: E402
from toride.migrate.cobol import parse_source  # noqa: E402

_CACHE = {}
_TMP = []


def need_cobc():
    exe = shutil.which("cobc")
    if not exe:
        pytest.skip("cobc (GnuCOBOL) is not installed")
    return exe


def scratch():
    if not _TMP:
        _TMP.append(tempfile.mkdtemp(prefix="toride_bp_"))
        atexit.register(shutil.rmtree, _TMP[0], ignore_errors=True)
    return _TMP[0]


def dev_programs():
    return sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(DEV, "*", "*.cob")))


def dev_cases(name):
    d = os.path.join(DEV, name)
    return [os.path.join(d, "sample")] + sorted(glob.glob(os.path.join(d, "samples_extra", "*")))


def load_module(py_path, tag):
    spec = importlib.util.spec_from_file_location("toride_gen_" + tag, py_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_pair(key, cobol_path=None, source=None):
    """(cobc binary path, generated python module) for a COBOL file or source text; cached."""
    if key in _CACHE:
        return _CACHE[key]
    d = os.path.join(scratch(), key)
    os.makedirs(d, exist_ok=True)
    if source is not None:
        cobol_path = os.path.join(d, key + ".cob")
        with open(cobol_path, "w", encoding="latin-1", newline="\n") as fh:
            fh.write(source)
    exe = os.path.join(d, key + ".bin")
    r = subprocess.run([need_cobc(), "-x", "-o", exe, cobol_path], capture_output=True, text=True)
    assert r.returncode == 0, "cobc failed for %s:\n%s" % (key, r.stderr)
    py = translate_file(cobol_path, os.path.join(d, "py"))
    _CACHE[key] = (exe, load_module(py, key))
    return _CACHE[key]


def _snapshot(wd, before):
    out = {}
    for root, _dirs, files in os.walk(wd):
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, wd)
            data = open(p, "rb").read()
            if before.get(rel) != data:
                out[rel] = data
    return out


def _prepare(files):
    wd = tempfile.mkdtemp(prefix="case_", dir=scratch())
    for name, data in (files or {}).items():
        with open(os.path.join(wd, name), "wb") as fh:
            fh.write(data)
    return wd


def run_cobol(exe, stdin=b"", files=None):
    """-> (stdout bytes, exit code, {file: bytes} written or changed)."""
    wd = _prepare(files)
    try:
        r = subprocess.run([exe], input=stdin, capture_output=True, cwd=wd, timeout=60)
        return r.stdout, r.returncode, _snapshot(wd, files or {})
    finally:
        shutil.rmtree(wd, ignore_errors=True)


def run_python(mod, stdin=b"", files=None):
    wd = _prepare(files)
    try:
        out = io.BytesIO()
        rc = mod.run(io.BytesIO(stdin), out, wd)
        return out.getvalue(), rc, _snapshot(wd, files or {})
    finally:
        shutil.rmtree(wd, ignore_errors=True)


def case_inputs(case_dir):
    stdin = b""
    p = os.path.join(case_dir, "stdin.txt")
    if os.path.exists(p):
        stdin = open(p, "rb").read()
    files = {}
    fd = os.path.join(case_dir, "files")
    if os.path.isdir(fd):
        for f in sorted(os.listdir(fd)):
            files[f] = open(os.path.join(fd, f), "rb").read()
    return stdin, files


def case_expected(case_dir):
    out = open(os.path.join(case_dir, "expected.stdout"), "rb").read()
    rc = int(open(os.path.join(case_dir, "expected.rc")).read().strip())
    files = {}
    fd = os.path.join(case_dir, "expected.files")
    if os.path.isdir(fd):
        for f in sorted(os.listdir(fd)):
            files[f] = open(os.path.join(fd, f), "rb").read()
    return out, rc, files


# ---------------------------------------------------------------- garbage inputs

_POOL = (b"0123456789" * 4 + b"ABCDEFGHIJKLMNOPQRSTUVWXYZ" + b"abcxyz" + b"   " * 6 +
         b"+-.,$*/#}{pqrsy" + b"\x00\x09\x0d\x7f\x80\x81\x82\xa0\xe0\xfc\xff")


def mutate(rng, data, allow_ctrl_c=False):
    """One garbage variant of ``data`` (a stdin stream or a line-sequential file)."""
    kind = rng.randrange(9)
    b = bytearray(data)
    if kind == 0 or not b:          # completely random lines
        lines = []
        for _ in range(rng.randrange(0, 12)):
            n = rng.choice([0, 1, 3, 9, 10, 20, 30, 40, 80, 200])
            lines.append(bytes(rng.choice(_POOL) for _ in range(n)))
        b = bytearray(b"\n".join(lines) + (b"\n" if rng.random() < 0.8 else b""))
    elif kind in (1, 2, 3):         # overwrite a few bytes
        for _ in range(rng.randrange(1, 6 if kind < 3 else 40)):
            b[rng.randrange(len(b))] = rng.choice(_POOL)
    elif kind == 4:                 # delete a slice
        i = rng.randrange(len(b))
        del b[i:i + rng.randrange(1, 12)]
    elif kind == 5:                 # insert garbage
        i = rng.randrange(len(b) + 1)
        b[i:i] = bytes(rng.choice(_POOL) for _ in range(rng.randrange(1, 15)))
    elif kind == 6:                 # truncate (often in the middle of a line)
        del b[rng.randrange(len(b) + 1):]
    elif kind == 7:                 # shuffle / duplicate lines
        lines = bytes(b).split(b"\n")
        rng.shuffle(lines)
        b = bytearray(b"\n".join(lines + lines[:rng.randrange(0, 3)]))
    else:                           # digits <-> other digits / signs in numeric-looking columns
        for i in range(len(b)):
            if 0x30 <= b[i] <= 0x39 and rng.random() < 0.3:
                b[i] = rng.choice(b"0123456789 9-+A")
    if not allow_ctrl_c:
        b = b.replace(b"\x03", b"?")
    return bytes(b)


def garbage_cases(name, count, seed):
    """Deterministic garbage (stdin, files) variants derived from the program's samples."""
    rng = random.Random("%s/%d" % (name, seed))
    base = [case_inputs(c) for c in dev_cases(name)]
    out = []
    for _ in range(count):
        stdin, files = rng.choice(base)
        if stdin.strip() and (not files or rng.random() < 0.5):
            stdin = mutate(rng, stdin)
        new_files = {}
        for f, data in files.items():
            r = rng.random()
            if r < 0.08:
                continue                      # file missing
            new_files[f] = mutate(rng, data) if r < 0.85 else data
        if not files and not stdin.strip():
            stdin = mutate(rng, b"")
        out.append((stdin, new_files))
    return out
