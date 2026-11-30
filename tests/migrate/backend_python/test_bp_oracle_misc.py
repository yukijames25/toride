"""Oracle tests: comparisons/conditions, STRING/UNSTRING/INSPECT/functions, control flow,
LINE SEQUENTIAL files and ACCEPT - cobc binary vs. generated Python."""
import os

import pytest

import bp_progs as P
import bp_util as U

SWEEP = int(os.environ.get("TORIDE_SWEEP", "0"))


def _same(exe, mod, stdin=b"", files=None):
    exp = U.run_cobol(exe, stdin, files)
    got = U.run_python(mod, stdin, files)
    if exp != got:
        a = exp[0].split(b"\n")
        b = got[0].split(b"\n")
        for i in range(max(len(a), len(b))):
            x = a[i] if i < len(a) else None
            y = b[i] if i < len(b) else None
            assert x == y, "first difference at output line %d (cobc first)" % i
    assert exp == got


def test_comparisons_and_conditions_match_cobc():
    exe, mod = U.build_pair("cmpmx", source=P.cmp_program())
    _same(exe, mod, P.cmp_stdin(1, 150 + 300 * SWEEP))


def test_string_unstring_inspect_functions_match_cobc():
    exe, mod = U.build_pair("strmx", source=P.str_program())
    _same(exe, mod, P.str_stdin(1, 150 + 300 * SWEEP))


@pytest.mark.parametrize("n", list(range(0, 10)) + [11, 99])
def test_control_flow_matches_cobc(n):
    exe, mod = U.build_pair("flow", source=P.flow_program())
    _same(exe, mod, b"%02d\n" % n)


A_DAT = b"abc\nabcdefghij\n\nx\ry\r\n\x00z\n  \nlast"


@pytest.mark.parametrize("a_dat", [A_DAT, b"", b"\n", b"one\n", b"\r", b"a\r\r\nb\r", None])
def test_line_sequential_files_match_cobc(a_dat):
    exe, mod = U.build_pair("files", source=P.file_program())
    _same(exe, mod, b"", {} if a_dat is None else {"A.DAT": a_dat})


@pytest.mark.parametrize("i", range(0, 10))
def test_file_errors_without_file_status_match_cobc(i):
    """Without FILE STATUS the runtime ends the program (exit code 1); stdout and files so far stay."""
    exe, mod = U.build_pair("nostatus", source=P.nostatus_program())
    _same(exe, mod, b"%d\nab\x03cd\n" % i, {"A.DAT": b"r1\nr2\n"})


def test_accept_matches_cobc():
    exe, mod = U.build_pair("accept", source=P.accept_program())
    lines = [b"abcdefgh", b"-12.5", b"12345", b"-77", b"12.34", b"ZZ99ZZ", b"5",
             b"", b"", b"", b"", b"", b"", b"",
             b"xy\r", b"+1,234.567", b"ab", b"99999", b"1e5", b"\x00\x00\x00\x00\x00", b"   7.5   ",
             b"  ", b"-", b"1 2", b"- 5", b".", b"A", b"00000000000000001"]
    big1 = b"x" * 8191          # exactly the buffer: the newline is left for the next ACCEPT
    big2 = b"x" * 9000 + b"yyy"  # longer: delivered in two pieces
    stdin = b"\n".join(lines) + b"\n" + big1 + b"\n" + big2 + b"\nlast-no-newline"
    _same(exe, mod, stdin)
    _same(exe, mod, b"only\n")
    _same(exe, mod, b"")
