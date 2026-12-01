import os
import sys
import time

import pytest

from conftest import make_variant, needs_cobc, needs_java, program
from toride.migrate.difftest.targets import (CobolTarget, CommandTarget, JavaTarget, PythonTarget,
                                             TargetSetupError, compile_cobol)
from toride.migrate.difftest.testcase import TestCase

LOOP_COB = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOOPER.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN   PIC X(4).
       01  WS-N    PIC 9(9) VALUE 0.
       PROCEDURE DIVISION.
           ACCEPT WS-IN
           DISPLAY "GOT " WS-IN
           IF WS-IN = "LOOP"
               PERFORM UNTIL 1 = 2
                   ADD 1 TO WS-N
               END-PERFORM
           END-IF
           STOP RUN.
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return str(path)


# ---------------------------------------------------------------- command
def test_command_target_stdout_exit_code_and_files():
    sh = "cat; printf 'new' > OUT.TXT; printf 'changed' > IN.TXT; cat KEEP.TXT >/dev/null; exit 3"
    with CommandTarget(["sh", "-c", sh]) as t:
        obs = t.run(TestCase(id="c", stdin=b"hello\x00\xff\n",
                             files={"IN.TXT": b"orig", "KEEP.TXT": b"same", "sub/DEEP.TXT": b"d"}))
    assert obs.stdout == b"hello\x00\xff\n" and obs.exit_code == 3
    assert not obs.timed_out and obs.error is None
    # created or modified only: KEEP.TXT and sub/DEEP.TXT were left alone
    assert obs.files == {"OUT.TXT": b"new", "IN.TXT": b"changed"}


def test_command_target_fresh_directory_per_case():
    with CommandTarget(["sh", "-c", "ls; touch LEFTOVER"]) as t:
        first = t.run(TestCase(id="a", files={"A.DAT": b"1"}))
        second = t.run(TestCase(id="b", files={"B.DAT": b"2"}))
    assert first.stdout == b"A.DAT\n" and second.stdout == b"B.DAT\n"


def test_command_target_timeout_kills_process_group():
    t0 = time.perf_counter()
    with CommandTarget(["sh", "-c", "echo start; sleep 30 & sleep 30"], timeout=0.5) as t:
        obs = t.run(TestCase(id="t"))
        after = t.run_many([TestCase(id="x", stdin=b"1"), TestCase(id="y", stdin=b"2")])
    assert obs.timed_out and obs.exit_code is None
    assert time.perf_counter() - t0 < 10
    assert [o.timed_out for o in after] == [True, True]


def test_command_target_parallel_keeps_order():
    with CommandTarget(["cat"], jobs=3) as t:
        cases = [TestCase(id=str(i), stdin=str(i).encode()) for i in range(40)]
        assert [o.stdout for o in t.run_many(cases)] == [c.stdin for c in cases]


def test_command_target_missing_command():
    with pytest.raises(TargetSetupError):
        CommandTarget(["definitely-not-a-command-xyz"]).prepare()
    with pytest.raises(TargetSetupError):
        CommandTarget([])


def test_command_target_stderr_is_recorded_not_output():
    with CommandTarget(["sh", "-c", "echo out; echo problem >&2"]) as t:
        obs = t.run(TestCase(id="e"))
    assert obs.stdout == b"out\n" and "problem" in obs.stderr_tail


# ------------------------------------------------------------------ COBOL
@needs_cobc
def test_cobol_target_runs_and_caches(cache_dir):
    with CobolTarget(program("calc.cob"), cache_dir=cache_dir) as t:
        obs = t.run(TestCase(id="1", stdin=b"ADD00200010000125\nXYZ\nEND\n"))
        binary = t.binary
    assert obs.stdout == (b"ADD      20.00       2.50 100\nERR XYZ\n"
                          b"TOTAL        22.50 COUNT 0001 ERRORS 0001\n")
    assert obs.exit_code == 4 and obs.files == {}
    mtime = os.stat(binary).st_mtime_ns
    t0 = time.perf_counter()
    with CobolTarget(program("calc.cob"), cache_dir=cache_dir) as t2:
        assert t2.binary == binary and os.stat(binary).st_mtime_ns == mtime     # not recompiled
    assert time.perf_counter() - t0 < 5


@needs_cobc
def test_cobol_target_reads_and_writes_files(cache_dir):
    with CobolTarget(program("filesum.cob"), cache_dir=cache_dir) as t:
        ok = t.run(TestCase(id="1", stdin=b"00100\n", files={
            "SALES.DAT": b"A0001TARO SUZUKC+0012345\nA0002" + "山田太郎商店".encode("cp932")[:10]
                         + b"D-0000050\nBAD\n"}))
        missing = t.run(TestCase(id="2", stdin=b"00100\n"))
    assert ok.exit_code == 0
    assert ok.stdout == b"BAD BAD  \nCOUNT 00002 TOTAL      123.95 AVG       62.0 BIG 00001\n"
    assert set(ok.files) == {"REPORT.DAT"}            # the unchanged input file is not "written"
    assert ok.files["REPORT.DAT"].startswith(b"A0001 TARO SUZ    123.45 *\n")
    assert missing.stdout == b"NO INPUT FILE\n" and missing.exit_code == 8


@needs_cobc
def test_cobol_target_timeout(tmp_path, cache_dir):
    src = write(tmp_path / "looper.cob", LOOP_COB)
    with CobolTarget(src, cache_dir=cache_dir, timeout=0.7) as t:
        hung = t.run(TestCase(id="h", stdin=b"LOOP\n"))
        fine = t.run(TestCase(id="f", stdin=b"OK\n"))
    assert hung.timed_out and hung.exit_code is None
    assert not fine.timed_out and fine.stdout == b"GOT OK  \n" and fine.exit_code == 0


@needs_cobc
def test_cobol_compile_error_is_a_setup_error(tmp_path, cache_dir):
    src = write(tmp_path / "bad.cob", "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. BAD.\n"
                                      "       PROCEDURE DIVISION.\n           MOVE 1 TO NOWHERE.\n")
    with pytest.raises(TargetSetupError) as e:
        CobolTarget(src, cache_dir=cache_dir).prepare()
    assert "NOWHERE" in str(e.value)
    with pytest.raises(TargetSetupError):
        compile_cobol(str(tmp_path / "missing.cob"), cache_dir=cache_dir)


@needs_cobc
def test_cobol_runtime_signal_abort_is_flagged(cache_dir):
    # a 0x03 byte makes libcob's ACCEPT raise SIGINT; such a run cannot serve as a reference
    with CobolTarget(program("calc.cob"), cache_dir=cache_dir) as t:
        obs = t.run(TestCase(id="s", stdin=b"ADD00200010000125\nAD\x0300200010000125\nEND\n"))
    assert obs.error is not None and "caught signal" in obs.error


# ----------------------------------------------------------------- Python
STATEFUL_PY = '''
import os, sys
COUNTER = []
import json
json.toride_leak = getattr(json, "toride_leak", 0)

def run(stdin, stdout, workdir):
    COUNTER.append(1)
    json.toride_leak += 1
    os.environ["TORIDE_LEAK"] = os.environ.get("TORIDE_LEAK", "") + "x"
    leftovers = sorted(os.listdir(workdir))
    with open(os.path.join(workdir, "STATE.TXT"), "w") as fh:
        fh.write("seen")
    stdout.write(("calls=%d leak=%d env=%s files=%s cwd_ok=%s\\n" % (
        len(COUNTER), json.toride_leak, os.environ["TORIDE_LEAK"], leftovers,
        os.path.realpath(os.getcwd()) == os.path.realpath(workdir))).encode())
    return 0
'''

MODES_PY = '''
import sys, time

def run(stdin, stdout, workdir):
    mode = stdin.readline().strip()
    stdout.write(b"mode " + mode + b"\\n")
    if mode == b"exit":
        sys.exit(7)
    if mode == b"exit-none":
        sys.exit()
    if mode == b"raise":
        raise ValueError("boom " + "x" * 10)
    if mode == b"loop":
        while True:
            pass
    if mode == b"sleep":
        time.sleep(60)
    if mode == b"print":
        print("stray print")            # must not corrupt the protocol or the output
    if mode == b"big":
        stdout.write(b"y" * 3_000_000)
    if mode == b"osexit":
        import os
        os._exit(9)
    if mode == b"rc300":
        return 300
    if mode == b"badrc":
        return "zero"
    return 5
'''


def test_python_target_state_isolation(tmp_path):
    mod = write(tmp_path / "stateful.py", STATEFUL_PY)
    with PythonTarget(mod) as t:
        outs = [t.run(TestCase(id=str(i))) for i in range(4)]
    expected = b"calls=1 leak=1 env=x files=[] cwd_ok=True\n"
    assert [o.stdout for o in outs] == [expected] * 4
    assert all(o.files == {"STATE.TXT": b"seen"} and o.exit_code == 0 for o in outs)


def test_python_target_exit_raise_and_misc(tmp_path):
    mod = write(tmp_path / "modes.py", MODES_PY)
    with PythonTarget(mod, timeout=5) as t:
        r = {m: t.run(TestCase(id=m, stdin=m.encode() + b"\n"))
             for m in ("ok", "exit", "exit-none", "raise", "print", "big", "osexit", "rc300", "badrc", "ok2")}
        assert t.restarts == 0                       # none of this needs a new worker
    assert (r["ok"].stdout, r["ok"].exit_code, r["ok"].error) == (b"mode ok\n", 5, None)
    assert (r["exit"].exit_code, r["exit"].error, r["exit"].stdout) == (7, None, b"mode exit\n")
    assert r["exit-none"].exit_code == 0
    assert r["raise"].exit_code == 1 and r["raise"].error.startswith("ValueError: boom")
    assert "Traceback" in r["raise"].stderr_tail and r["raise"].stdout == b"mode raise\n"
    assert r["print"].stdout == b"mode print\n" and "stray print" in r["print"].stderr_tail
    assert len(r["big"].stdout) == 3_000_000 + len(b"mode big\n")
    assert r["osexit"].error and "died" in r["osexit"].error and r["osexit"].exit_code == 9
    assert r["rc300"].exit_code == 300 & 0xFF        # what the OS would report
    assert r["badrc"].error and "expected int" in r["badrc"].error
    assert r["ok2"].stdout == b"mode ok2\n" and r["ok2"].error is None


def test_python_target_timeout_then_continues(tmp_path):
    mod = write(tmp_path / "modes.py", MODES_PY)
    with PythonTarget(mod, timeout=0.6) as t:
        t0 = time.perf_counter()
        seq = [t.run(TestCase(id=m, stdin=m.encode() + b"\n")) for m in ("ok", "loop", "ok", "sleep", "ok")]
        elapsed = time.perf_counter() - t0
    assert [o.timed_out for o in seq] == [False, True, False, True, False]
    assert [o.stdout for o in seq if not o.timed_out] == [b"mode ok\n"] * 3
    assert elapsed < 8


def test_python_target_worker_crash_restarts(tmp_path):
    mod = write(tmp_path / "killer.py", '''
import os, signal
def run(stdin, stdout, workdir):
    if stdin.read() == b"kill-server":
        os.kill(os.getppid(), signal.SIGKILL)
        import time; time.sleep(5)
    stdout.write(b"alive\\n")
    return 0
''')
    with PythonTarget(mod, timeout=3) as t:
        a = t.run(TestCase(id="a"))
        b = t.run(TestCase(id="b", stdin=b"kill-server"))
        c = t.run(TestCase(id="c"))
        assert t.restarts == 1
    assert a.stdout == b"alive\n" and c.stdout == b"alive\n" and c.error is None
    assert b.error is not None


def test_python_target_bad_modules(tmp_path):
    with pytest.raises(TargetSetupError):
        PythonTarget(str(tmp_path / "missing.py")).prepare()
    syntax = write(tmp_path / "syntax.py", "def run(:\n")
    with PythonTarget(syntax) as t:
        obs = t.run(TestCase(id="s"))
    assert obs.error and "SyntaxError" in obs.error
    norun = write(tmp_path / "norun.py", "X = 1\n")
    with PythonTarget(norun) as t:
        assert "no callable run" in t.run(TestCase(id="n")).error


def test_python_target_coverage_probe(tmp_path):
    with PythonTarget(program("calc.py"), coverage=True) as t:
        empty = t.run(TestCase(id="e"))
        add = t.run(TestCase(id="a", stdin=b"ADD00200010000125\nEND\n"))
        sig_empty = t.coverage_signature(TestCase(id="e"))
        sig_add = t.coverage_signature(TestCase(id="a", stdin=b"ADD00200010000125\nEND\n"))
    assert set(empty.coverage["lines"]) < set(add.coverage["lines"])
    # arcs are not nested (the empty run takes the "loop skipped" arc), but the
    # run that processes a record takes many more of them
    assert sig_empty != sig_add and len(sig_add) > len(sig_empty) + 10
    assert add.stdout.startswith(b"ADD      20.00")     # tracing does not change behaviour


def test_python_target_matches_running_the_module_as_a_script():
    case = TestCase(id="x", stdin=b"ADD00200010000125\nSUB99900010000125\nEND\n")
    with PythonTarget(program("calc.py")) as a, CommandTarget([sys.executable, program("calc.py")]) as b:
        oa, ob = a.run(case), b.run(case)
    assert (oa.stdout, oa.exit_code) == (ob.stdout, ob.exit_code) and oa.exit_code == 4


# ------------------------------------------------------------------- Java
JAVA_MODES = '''
import java.io.*;
import java.nio.file.*;

public class Main {
    static int calls = 0;
    public static int run(InputStream stdin, PrintStream stdout, Path workDir) throws Exception {
        calls++;
        String mode = new String(stdin.readAllBytes(), "ISO-8859-1").trim();
        stdout.print("mode " + mode + " calls=" + calls + "\\n");
        if (mode.equals("raise")) throw new IllegalStateException("boom");
        if (mode.equals("loop")) { while (true) { } }
        if (mode.equals("exit")) System.exit(6);
        if (mode.equals("stray")) System.out.println("stray");
        if (mode.equals("file")) {
            Files.write(workDir.resolve("OUT.DAT"), Files.readAllBytes(workDir.resolve("IN.DAT")));
            Files.write(workDir.resolve("IN.DAT"), new byte[] {(byte) 0x95, 0x5c});
        }
        if (mode.equals("rc")) return 300;
        return 2;
    }
    public static void main(String[] a) throws Exception { System.exit(run(System.in, System.out, Paths.get(""))); }
}
'''


@needs_java
def test_java_target_modes(tmp_path, cache_dir):
    write(tmp_path / "prog" / "Main.java", JAVA_MODES)
    with JavaTarget(str(tmp_path / "prog"), cache_dir=cache_dir, timeout=1.5) as t:
        ok = t.run(TestCase(id="ok", stdin=b"ok\n"))
        again = t.run(TestCase(id="ok", stdin=b"ok\n"))
        raised = t.run(TestCase(id="r", stdin=b"raise\n"))
        stray = t.run(TestCase(id="s", stdin=b"stray\n"))
        filed = t.run(TestCase(id="f", stdin=b"file\n", files={"IN.DAT": b"abc", "KEEP.DAT": b"k"}))
        rc = t.run(TestCase(id="rc", stdin=b"rc\n"))
        assert t.restarts == 0
        hung = t.run(TestCase(id="h", stdin=b"loop\n"))
        after_hang = t.run(TestCase(id="ok", stdin=b"ok\n"))
        exited = t.run(TestCase(id="x", stdin=b"exit\n"))
        after_exit = t.run(TestCase(id="ok", stdin=b"ok\n"))
        assert t.restarts == 2
    # a new class loader per case: the static counter never survives
    for o in (ok, again, after_hang, after_exit):
        assert (o.stdout, o.exit_code, o.error, o.timed_out) == (b"mode ok calls=1\n", 2, None, False)
    assert raised.error and "IllegalStateException" in raised.error and raised.exit_code == 1
    assert raised.stdout == b"mode raise calls=1\n" and "boom" in raised.stderr_tail
    assert stray.stdout == b"mode stray calls=1\n"
    assert filed.files == {"OUT.DAT": b"abc", "IN.DAT": b"\x95\x5c"}
    assert rc.exit_code == 300 & 0xFF
    assert hung.timed_out
    assert exited.error and "System.exit" in exited.error and exited.exit_code == 6


@needs_java
def test_java_target_setup_errors(tmp_path, cache_dir):
    with pytest.raises(TargetSetupError):
        JavaTarget(str(tmp_path / "empty"), cache_dir=cache_dir).prepare()
    write(tmp_path / "bad" / "Main.java", "public class Main { int x = ; }")
    with pytest.raises(TargetSetupError) as e:
        JavaTarget(str(tmp_path / "bad"), cache_dir=cache_dir).prepare()
    assert "javac failed" in str(e.value)
    write(tmp_path / "other" / "Other.java", "public class Other { }")
    with JavaTarget(str(tmp_path / "other"), cache_dir=cache_dir) as t:      # no Main class
        obs = t.run(TestCase(id="x"))
    assert obs.error and "ClassNotFoundException" in obs.error


@needs_java
def test_java_target_main_class_option(tmp_path, cache_dir):
    make_variant(program("calc_java/Main.java"), str(tmp_path / "p" / "Calc.java"),
                 "public class Main {", "public class Calc {")
    with JavaTarget(str(tmp_path / "p"), "Calc", cache_dir=cache_dir) as t:
        obs = t.run(TestCase(id="1", stdin=b"ADD00200010000125\nEND\n"))
    assert obs.stdout == b"ADD      20.00       2.50 100\nTOTAL        22.50 COUNT 0001 ERRORS 0000\n"
    assert obs.exit_code == 0
