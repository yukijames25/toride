"""Contract 3 and the 'never guess' rule."""
import os
import re

import pytest

import harness as h
from toride.migrate.backends.java import generate, translate_file
from toride.migrate.cobol import UnsupportedFeature, parse_source

SRC = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. T.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  T.
           05 E PIC X(2) OCCURS 3 TIMES INDEXED BY IX.
       01  P PIC S9(3) COMP-3.
       01  A PIC 9V9 VALUE 1.5.
       PROCEDURE DIVISION.
       M.
%s
           STOP RUN.
"""


def test_generated_source_shape(tmp_path):
    path = translate_file(os.path.join(h.DEV, "GRADES", "GRADES.cob"), str(tmp_path))
    text = open(path, encoding="ascii").read()
    assert os.path.isfile(os.path.join(str(tmp_path), "TorideRt.java"))
    assert "public static int run(java.io.InputStream stdin, java.io.PrintStream stdout, java.nio.file.Path workDir)" in text
    assert "public static void main(String[] args)" in text
    assert text.count("System.exit") == 1
    assert "differential testing" in text.split("\n", 5)[3] + text.split("\n", 5)[2]
    assert "// line " in text and "0000-MAIN" in text.replace("_", "-")
    # no mutable statics: the only static field is a constant
    statics = [l for l in text.split("\n") if re.match(r"\s*(private|public)?\s*static\s+(?!final|int run|void main)", l)]
    assert statics == []
    rt = open(os.path.join(str(tmp_path), "TorideRt.java"), encoding="ascii").read()
    assert "System.exit" not in rt and "double" not in rt.replace("// ", "")


@pytest.mark.parametrize("stmt", [
    '           SEARCH E AT END DISPLAY 1 WHEN E (IX) = "A" DISPLAY 2.',
    "           COMPUTE P = 2 ** A",
    '           MOVE "X" TO P',
    "           DISPLAY FUNCTION MOD (7 3)",
])
def test_unsupported_is_reported_not_guessed(stmt, tmp_path):
    prog = parse_source(SRC % stmt, name="t")
    with pytest.raises(UnsupportedFeature):
        generate(prog, str(tmp_path))
