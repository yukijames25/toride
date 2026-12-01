"""The back end refuses what it cannot translate faithfully (never a guess)."""
import pytest

import bp_progs as P
from toride.migrate.backends.python import generate
from toride.migrate.cobol import UnsupportedFeature, parse_source

CASES = {
    "non-integer exponent": ("01 A PIC 9V9 VALUE 2.\n01 R PIC 9(3)V99.", "COMPUTE R = A ** 0.5\nSTOP RUN."),
    "negative literal exponent": ("01 A PIC 9V9 VALUE 2.\n01 R PIC 9(3)V99.", "COMPUTE R = A ** -1\nSTOP RUN."),
    "display of numeric function": ("01 A PIC 9V9 VALUE 2.", "DISPLAY FUNCTION MOD(7, 3)\nSTOP RUN."),
    "space to numeric": ("01 A PIC 9(3).", "MOVE SPACES TO A\nSTOP RUN."),
    "non-digit literal to numeric": ("01 A PIC 9(3).", 'MOVE "AB" TO A\nSTOP RUN.'),
    "high-value to comp": ("01 A PIC 9(3) COMP.", "MOVE HIGH-VALUES TO A\nSTOP RUN."),
    "inspect before+after": ("01 A PIC X(9).", 'INSPECT A REPLACING ALL "A" BY "B" AFTER "," BEFORE "."\nSTOP RUN.'),
    "non-integer numeric to alnum": ("01 A PIC 9V9.\n01 X PIC X(4).", "MOVE A TO X\nSTOP RUN."),
    "search": ("01 T.\n  05 E PIC X OCCURS 3 INDEXED BY I.",
               'SEARCH E AT END DISPLAY "N" WHEN E(I) = "A" DISPLAY "Y" END-SEARCH\nSTOP RUN.'),
}


@pytest.mark.parametrize("key", sorted(CASES))
def test_unsupported_feature_is_reported(key, tmp_path):
    data, proc = CASES[key]
    prog = parse_source(P.program(data, proc), name="t")
    with pytest.raises(UnsupportedFeature) as e:
        generate(prog, str(tmp_path))
    assert e.value.feature
    assert not list(tmp_path.iterdir())      # nothing is written when translation is refused


def test_file_outside_workdir_is_refused(tmp_path):
    env = 'SELECT F ASSIGN TO "../X.DAT" ORGANIZATION IS LINE SEQUENTIAL.'
    data = "FILE SECTION.\nFD F.\n01 R PIC X(5).\nWORKING-STORAGE SECTION.\n01 A PIC X."
    prog = parse_source(P.program(data, "OPEN INPUT F\nSTOP RUN.", env=env), name="t")
    with pytest.raises(UnsupportedFeature):
        generate(prog, str(tmp_path))
