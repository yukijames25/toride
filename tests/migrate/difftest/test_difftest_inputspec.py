import glob
import os

import pytest

from conftest import ROOT, program
from toride.migrate.difftest.inputspec import (analyze_pic, extract_input_spec,
                                               extract_input_spec_from_text)


def cob(body: str) -> str:
    """Fixed-format source from indented lines."""
    return "\n".join("       " + line for line in body.strip("\n").splitlines()) + "\n"


def test_calc_stdin_layout():
    spec = extract_input_spec(program("calc.cob"))
    assert spec.program_id == "CALC"
    assert spec.files == [] and len(spec.accepts) == 1
    acc = spec.accepts[0]
    assert acc.target == "IN-REC" and acc.in_loop and acc.layout.is_group and acc.layout.length == 17
    got = [(f.name, f.offset, f.length, f.category, f.digits, f.scale, f.signed) for f in acc.layout.fields]
    assert got == [
        ("IN-CODE", 0, 3, "alphanumeric", 0, 0, False),
        ("IN-QTY", 3, 3, "numeric", 3, 0, False),
        ("IN-PRICE", 6, 7, "numeric", 7, 2, False),
        ("IN-RATE", 13, 4, "numeric", 4, 3, False),
    ]
    # 88-level value and EVALUATE ... WHEN literals attach to the field
    assert acc.layout.fields[0].literals == ["END", "ADD", "SUB", "RST"]
    # thresholds compared with a non-input item are kept as program-wide literals
    assert {"1000", "10000", "2000"} <= set(spec.numeric_literals)
    assert {"END", "ADD", "SUB", "RST"} <= set(spec.string_literals)
    assert "TOTAL " not in spec.string_literals      # DISPLAY text is not a comparison literal
    strong = [(t.field, t.value) for t in spec.terminators if t.strong]
    assert ("IN-CODE", "END") in strong               # PERFORM UNTIL IS-END
    assert ("", " ") in strong                        # ... OR IN-REC = SPACES


def test_filesum_file_layout():
    spec = extract_input_spec(program("filesum.cob"))
    assert [(a.target, a.in_loop) for a in spec.accepts] == [("WS-PARM", False)]
    assert spec.accepts[0].layout.fields[0].category == "numeric"
    assert len(spec.files) == 1                       # REPORT.DAT is opened OUTPUT: not an input
    fs = spec.files[0]
    assert (fs.select_name, fs.file_name, fs.name_is_literal, fs.record_length) == \
        ("SALES-FILE", "SALES.DAT", True, 24)
    fields = {f.name: f for f in fs.layouts[0].fields}
    assert [(f.name, f.offset, f.length) for f in fs.layouts[0].fields] == [
        ("S-ID", 0, 5), ("S-NAME", 5, 10), ("S-KIND", 15, 1), ("S-AMOUNT", 16, 8)]
    amt = fields["S-AMOUNT"]
    assert (amt.digits, amt.scale, amt.signed, amt.sign_leading, amt.sign_separate) == (7, 2, True, True, True)
    assert fields["S-KIND"].literals == ["C", "D"]


def test_elementary_accepts_usage_sizes_and_occurs():
    spec = extract_input_spec_from_text(cob("""
IDENTIFICATION DIVISION.
PROGRAM-ID. T1.
DATA DIVISION.
WORKING-STORAGE SECTION.
01  WS-N            PIC S9(3)V99.
01  WS-NAME         PIC X(12).
01  WS-REC.
    05  R-PACKED    PIC S9(5) COMP-3.
    05  R-BIN       PIC 9(9) COMP.
    05  R-TAB       OCCURS 3 TIMES.
        10  R-A     PIC X(2).
        10  R-B     PIC 9(2).
    05  R-SIGNED    PIC S9(4) SIGN IS TRAILING SEPARATE.
    05  R-EDIT      PIC ZZ,ZZ9.99.
PROCEDURE DIVISION.
    ACCEPT WS-N.
    ACCEPT WS-NAME
    ACCEPT WS-REC
    IF WS-N > 99.5 OR WS-N = -1 DISPLAY "BIG".
    STOP RUN.
"""))
    n, name, rec = [a.layout for a in spec.accepts]
    assert not n.is_group and n.fields[0].category == "numeric"
    assert (n.fields[0].digits, n.fields[0].scale, n.fields[0].signed) == (5, 2, True)
    assert n.fields[0].literals == ["99.5", "-1"]
    assert name.fields[0].category == "alphanumeric" and name.length == 12
    got = [(f.name, f.offset, f.length, f.category) for f in rec.fields]
    assert got == [
        ("R-PACKED", 0, 3, "binary"), ("R-BIN", 3, 4, "binary"),
        ("R-A(1)", 7, 2, "alphanumeric"), ("R-B(1)", 9, 2, "numeric"),
        ("R-A(2)", 11, 2, "alphanumeric"), ("R-B(2)", 13, 2, "numeric"),
        ("R-A(3)", 15, 2, "alphanumeric"), ("R-B(3)", 17, 2, "numeric"),
        ("R-SIGNED", 19, 5, "numeric"), ("R-EDIT", 24, 9, "edited"),
    ]
    assert rec.length == 33
    assert all(not a.in_loop for a in spec.accepts)


def test_unknown_things_degrade_to_x80():
    spec = extract_input_spec_from_text(cob("""
IDENTIFICATION DIVISION.
PROGRAM-ID. T2.
PROCEDURE DIVISION.
    ACCEPT WS-MISSING
    ACCEPT WS-TODAY FROM DATE
    STOP RUN.
"""))
    assert len(spec.accepts) == 1                       # FROM DATE is not standard input
    lay = spec.accepts[0].layout
    assert not lay.known and lay.length == 80 and lay.fields[0].category == "alphanumeric"
    assert any("WS-MISSING" in w for w in spec.warnings)
    assert any("FROM DATE" in w for w in spec.warnings)


@pytest.mark.parametrize("text", ["", "garbage (((( \"unterminated\n", "\x00\xff\n" * 10,
                                  "       PROCEDURE DIVISION.\n           ACCEPT\n",
                                  "       DATA DIVISION.\n       01 X PIC.\n       01 PIC X(.\n"])
def test_scanner_never_raises(text):
    spec = extract_input_spec_from_text(text)
    assert spec.accepts == [] or spec.accepts[0].layout.length > 0


def test_redefines_views_and_numeric_tests():
    spec = extract_input_spec_from_text(cob("""
IDENTIFICATION DIVISION.
PROGRAM-ID. T3.
DATA DIVISION.
WORKING-STORAGE SECTION.
01  WS-LINE             PIC X(20).
01  WS-FIELDS REDEFINES WS-LINE.
    05  F-KIND          PIC X.
        88  KIND-A      VALUE "A".
    05  F-AMT-X         PIC X(7).
    05  F-AMT REDEFINES F-AMT-X PIC 9(5)V99.
    05  F-QTY-X         PIC X(3).
    05  FILLER          PIC X(9).
01  WS-EOF              PIC X VALUE "N".
PROCEDURE DIVISION.
MAIN.
    PERFORM READ-ONE
    PERFORM UNTIL WS-EOF = "Y"
        IF F-QTY-X IS NOT NUMERIC DISPLAY "BAD" END-IF
        IF F-AMT > 500 DISPLAY "BIG" END-IF
        PERFORM READ-ONE
    END-PERFORM
    STOP RUN.
READ-ONE.
    ACCEPT WS-LINE
    IF WS-LINE (1:3) = "END" MOVE "Y" TO WS-EOF.
"""))
    acc = spec.accepts[0]
    assert acc.in_loop and acc.layout.is_group and acc.layout.length == 20
    f = {x.name: x for x in acc.layout.fields}
    assert list(f) == ["F-KIND", "F-AMT-X", "F-QTY-X", "FILLER"]
    assert (f["F-AMT-X"].category, f["F-AMT-X"].digits, f["F-AMT-X"].scale) == ("numeric", 7, 2)
    assert f["F-AMT-X"].also_text and f["F-AMT-X"].literals == ["500"]
    assert f["F-QTY-X"].category == "numeric" and f["F-QTY-X"].also_text      # IS NUMERIC test
    assert "END" in acc.layout.literals
    assert [(t.field, t.value, t.strong) for t in spec.terminators] == [("", "END", False)]


def test_unstring_delimited_file_and_table_keys():
    spec = extract_input_spec_from_text(cob("""
IDENTIFICATION DIVISION.
PROGRAM-ID. T4.
ENVIRONMENT DIVISION.
INPUT-OUTPUT SECTION.
FILE-CONTROL.
    SELECT IN-FILE ASSIGN TO WS-FNAME ORGANIZATION IS LINE SEQUENTIAL.
    SELECT OUT-FILE ASSIGN TO 'OUT.TXT' ORGANIZATION IS LINE SEQUENTIAL.
DATA DIVISION.
FILE SECTION.
FD  IN-FILE.
01  IN-REC              PIC X(60).
FD  OUT-FILE.
01  OUT-REC             PIC X(60).
WORKING-STORAGE SECTION.
01  WS-FNAME            PIC X(8) VALUE "DATA.CSV".
01  WS-ID               PIC 9(4).
01  WS-NAME             PIC X(10).
01  WS-CUR              PIC X(3).
01  RATE-VALUES.
    05  FILLER          PIC X(6) VALUE "JPY100".
    05  FILLER          PIC X(6) VALUE "USD015".
01  RATE-TABLE REDEFINES RATE-VALUES.
    05  RT-ENTRY OCCURS 2 TIMES.
        10  RT-CODE     PIC X(3).
        10  RT-RATE     PIC 9(3).
PROCEDURE DIVISION.
    OPEN INPUT IN-FILE OUTPUT OUT-FILE
    READ IN-FILE AT END CONTINUE END-READ
    UNSTRING IN-REC DELIMITED BY "," INTO WS-ID WS-NAME WS-CUR END-UNSTRING
    EVALUATE WS-CUR WHEN "JPY" CONTINUE WHEN OTHER CONTINUE END-EVALUATE
    STOP RUN.
"""))
    assert [f.file_name for f in spec.files] == ["DATA.CSV"]     # resolved through the VALUE clause
    lay = spec.files[0].layouts[0]
    assert lay.delimiter == "," and not lay.fixed
    assert [(f.name, f.category) for f in lay.fields] == [
        ("WS-ID", "numeric"), ("WS-NAME", "alphanumeric"), ("WS-CUR", "alphanumeric")]
    assert lay.fields[2].literals == ["JPY"]
    assert spec.table_keys == ["JPY", "USD"]


def test_free_format_and_lowercase():
    spec = extract_input_spec_from_text(
        "identification division.\nprogram-id. free1.\ndata division.\nworking-storage section.\n"
        "01 ws-in. *> comment\n   05 a pic 9(2).\n   05 b pic x(3).\n"
        "procedure division.\n    accept ws-in\n    if b = 'abc' display 'x' end-if\n    stop run.\n")
    lay = spec.accepts[0].layout
    assert [(f.name, f.length) for f in lay.fields] == [("A", 2), ("B", 3)]
    assert lay.fields[1].literals == ["abc"]


def test_analyze_pic():
    assert analyze_pic("S9(5)V99") == {"category": "numeric", "length": 7, "digits": 7, "scale": 2, "signed": True}
    assert analyze_pic("X(10)")["length"] == 10
    assert analyze_pic("Z(6)9.99")["category"] == "edited" and analyze_pic("Z(6)9.99")["length"] == 10
    assert analyze_pic("A(4)")["category"] == "alphabetic"


def test_dev_corpus_smoke():
    """Every program in the (read-only) dev corpus yields a usable spec."""
    sources = sorted(glob.glob(os.path.join(ROOT, "eval", "corpus", "dev", "*", "*.cob")))
    if not sources:
        pytest.skip("eval/corpus/dev not present")
    for src in sources:
        spec = extract_input_spec(src)
        assert spec.accepts or spec.files, src
        for a in spec.accepts:
            assert a.layout.length > 0 and a.layout.fields, src
        for f in spec.files:
            assert f.file_name and f.record_length > 0, src
