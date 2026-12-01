"""Literal bytes that need care in a Java string literal (X'0A', X'0D', quote, backslash, ...)."""
import os

import pytest

import harness as h

pytestmark = pytest.mark.skipif(not (h.HAVE_JAVA and h.HAVE_COBC), reason="cobc/javac not installed")

HEAD = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HEXLIT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  F PIC X(3).
       01  V PIC X(4) VALUE X"0A0D5C22".
       PROCEDURE DIVISION.
       M.
           DISPLAY "V[" V "]".
"""


def _same_output(body, tmp_path):
    cob = os.path.join(str(tmp_path), "HEXLIT.cob")
    with open(cob, "w", encoding="ascii") as f:
        f.write(HEAD + "".join("           %s\n" % s for s in body) + "           STOP RUN.\n")
    exe = h.build_cobol(cob, str(tmp_path))
    jd = h.translate(cob, os.path.join(str(tmp_path), "java"))
    out, rc, _ = h.run_cobol(exe, b"", {})
    jout, jrc, _ = h.run_java_batch(jd, [(b"", {})])[0]
    assert jout == out
    assert jrc == str(rc)
    return out


def test_line_terminator_bytes_in_hex_literals(tmp_path):
    body = []
    for hx in ("410A42", "410D42", "0D0A42", "410A0D"):
        body += ['MOVE X"%s" TO F.' % hx,
                 'DISPLAY "[" F "]".',
                 'IF F = X"%s" DISPLAY "EQ" ELSE DISPLAY "NE".' % hx,
                 'DISPLAY "<" X"%s" ">".' % hx]
    out = _same_output(body, tmp_path)
    assert b"[A\nB]" in out and b"[A\rB]" in out and b"NE" not in out


def test_every_byte_value_in_a_hex_literal(tmp_path):
    body = []
    for b in range(256):
        body += ['MOVE X"41%02X42" TO F.' % b, 'DISPLAY "%d[" F "]".' % b]
    out = _same_output(body, tmp_path)
    assert len(out) == sum(len(b"%d[" % b) + 5 for b in range(256)) + len(b"V[\n\r\\\"]\n")
