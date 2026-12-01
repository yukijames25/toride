import pytest

from toride.migrate.sast import cobol_checks
from toride.migrate.sast.cobol_checks import RULES, logical_lines, scan_file, scan_source, tokenize

HEAD = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. T.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT DYN-FILE ASSIGN TO WS-FNAME
               ORGANIZATION IS LINE SEQUENTIAL.
           SELECT FIX-FILE ASSIGN TO "FIXED.DAT"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  DYN-FILE.
       01  DYN-REC PIC X(80).
       FD  FIX-FILE.
       01  FIX-REC PIC X(80).
       WORKING-STORAGE SECTION.
       01  WS-FNAME PIC X(40).
       01  WS-OTHER PIC X(40).
       01  WS-USER PIC X(20).
       01  WS-CMD PIC X(80).
       01  WS-SQL PIC X(200).
       01  WS-IDX PIC 99.
       01  WS-N PIC 99.
       01  WS-BALANCE PIC S9(7)V99.
       01  WS-AMT PIC 9(5)V99.
       01  WS-COUNT PIC 9(5).
       01  WS-DB-PASSWORD PIC X(20).
       01  WS-TBL.
           05  WS-ENT PIC X(4) OCCURS 10 TIMES.
"""


def prog(body: str, extra_data: str = "") -> str:
    lines = "".join(f"           {ln.strip()}\n" for ln in body.strip().splitlines())
    return HEAD + extra_data + "       PROCEDURE DIVISION.\n       MAIN-PARA.\n" + lines


def ids(source: str) -> list[str]:
    return [f.rule_id for f in scan_source(source, "t.cob")]


def test_every_rule_has_id_cwe_severity_and_rationale():
    assert len(RULES) >= 8
    for rid, rule in RULES.items():
        assert rid == rule.id and rid.startswith("COB-")
        assert rule.cwe.startswith("CWE-") and rule.severity in ("info", "low", "medium", "high")
        assert rule.rationale and "\n" not in rule.rationale
    assert {r.cwe for r in RULES.values()} >= {"CWE-798", "CWE-78", "CWE-22", "CWE-89", "CWE-532",
                                                "CWE-190", "CWE-129"}
    assert RULES["COB-ARITH-001"].severity == "info" and RULES["COB-IDX-001"].severity == "info"


def test_plain_program_has_no_findings():
    assert ids(prog("""
        ACCEPT WS-USER.
        OPEN INPUT FIX-FILE.
        DISPLAY "HELLO " WS-USER.
        ADD 1 TO WS-COUNT.
        STOP RUN.
    """)) == []


# -- source format ---------------------------------------------------------------------------
def test_comment_lines_are_ignored():
    src = prog("""
        ACCEPT WS-USER.
        STOP RUN.
    """) + '      * CALL "SYSTEM" USING WS-USER.\n      / DISPLAY WS-DB-PASSWORD.\n'
    assert ids(src) == []


def test_inline_comment_is_ignored_but_literal_containing_marker_is_kept():
    src = prog("""
        ACCEPT WS-USER. *> CALL "SYSTEM" USING WS-USER
        DISPLAY "*> not a comment " WS-DB-PASSWORD.
    """)
    assert ids(src) == ["COB-LOG-001"]


def test_sequence_numbers_and_text_after_column_72_are_ignored():
    line = '000100     CALL "SYSTEM" USING WS-USER.'
    src = prog("ACCEPT WS-USER.") + line.ljust(72) + "DISPLAY WS-DB-PASSWORD\n"
    assert ids(src) == ["COB-CMD-001"]


def test_continuation_line_joins_a_split_literal():
    extra = ('       01  WS-API-KEY PIC X(30) VALUE "EXAMPLE-NOT-\n'
             '      -    "A-SECRET".\n')
    found = scan_source(prog("STOP RUN.", extra), "t.cob")
    assert [f.rule_id for f in found] == ["COB-CRED-001"]
    assert found[0].line == HEAD.count("\n") + 1            # reported on the first line
    assert "EXAMPLE" not in found[0].snippet                 # the literal is masked
    toks = [t.text for t in tokenize(prog("STOP RUN.", extra)) if t.kind == "str"]
    assert "EXAMPLE-NOT-A-SECRET" in toks


def test_continuation_line_joins_a_split_word():
    # GnuCOBOL joins the continued word without a space (checked with cobc 3.x: WS-U / -SER)
    src = prog("ACCEPT WS-USER.") + ('           CALL "SYSTEM" USING WS-U\n'
                                      "      -        SER.\n")
    found = scan_source(src, "t.cob")
    assert [(f.rule_id, f.severity) for f in found] == [("COB-CMD-001", "high")]


def test_free_format_source():
    src = """>>SOURCE FORMAT FREE
identification division.
program-id. t.
data division.
working-storage section.
01 ws-cmd pic x(80).
01 db-password pic x(20) value "EXAMPLE-NOT-A-SECRET".
* a comment: call "SYSTEM" using ws-cmd
procedure division.
    accept ws-cmd
    call "SYSTEM" using ws-cmd *> trailing comment
    stop run.
"""
    assert ids(src) == ["COB-CRED-001", "COB-CMD-001"]
    assert all(no != 8 for no, _ in logical_lines(src))


# -- hardcoded credentials ----------------------------------------------------------------------
@pytest.mark.parametrize("decl,expect", [
    ('01 WS-PASSWORD PIC X(20) VALUE "EXAMPLE-NOT-A-SECRET".', True),
    ('01 DB-PASSWD PIC X(20) VALUE "EXAMPLE-NOT-A-SECRET".', True),
    ('01 FTP-PWD PIC X(20) VALUE \'EXAMPLE-NOT-A-SECRET\'.', True),
    ('01 WS-SECRET PIC X(20) VALUE "EXAMPLE-NOT-A-SECRET".', True),
    ('01 AUTH-TOKEN PIC X(20) VALUE IS "EXAMPLE-NOT-A-SECRET".', True),
    ('01 WS-API-KEY PIC X(20) VALUE "EXAMPLE-NOT-A-SECRET".', True),
    ('78 ENCRYPT-KEY VALUE "EXAMPLE-NOT-A-SECRET".', True),
    ('01 WS-PASSWORD PIC X(20) VALUE SPACES.', False),          # initialiser, not a credential
    ('01 WS-PASSWORD PIC X(20) VALUE "        ".', False),
    ('01 WS-PASSWORD PIC X(20).', False),
    ('01 WS-REC-KEY PIC X(8) VALUE "ABCDEFGH".', False),        # record key, not a secret
    ('01 WS-SORT-KEY PIC X(8) VALUE "ABCDEFGH".', False),
    ('01 WS-TITLE PIC X(20) VALUE "PASSWORD REPORT".', False),  # the *name* decides
])
def test_hardcoded_credential_value(decl, expect):
    got = ids(prog("STOP RUN.", f"       {decl}\n"))
    assert got == (["COB-CRED-001"] if expect else [])


def test_hardcoded_credential_condition_name_move_and_compare():
    extra = ('       01  WS-PASSWORD-IN PIC X(20).\n'
             '           88  PW-OK VALUE "EXAMPLE-NOT-A-SECRET".\n')
    assert ids(prog("STOP RUN.", extra)) == ["COB-CRED-001"]
    assert ids(prog('MOVE "EXAMPLE-NOT-A-SECRET" TO WS-DB-PASSWORD.')) == ["COB-CRED-001"]
    assert ids(prog("MOVE SPACES TO WS-DB-PASSWORD.")) == []
    assert ids(prog('IF WS-DB-PASSWORD = "EXAMPLE-NOT-A-SECRET" CONTINUE.')) == ["COB-CRED-001"]
    assert ids(prog('IF WS-DB-PASSWORD NOT EQUAL TO "EXAMPLE-NOT-A-SECRET" CONTINUE.')) == ["COB-CRED-001"]
    assert ids(prog("IF WS-DB-PASSWORD = WS-USER CONTINUE.")) == []


# -- command execution -----------------------------------------------------------------------------
def test_call_system_with_input_is_high():
    found = scan_source(prog("""
        ACCEPT WS-USER.
        STRING "ls " WS-USER DELIMITED BY SIZE INTO WS-CMD.
        CALL "SYSTEM" USING WS-CMD.
    """), "t.cob")
    assert [(f.rule_id, f.cwe, f.severity) for f in found] == [("COB-CMD-001", "CWE-78", "high")]
    assert found[0].tool == "toride-cobol" and found[0].category == "command-injection"
    assert 'CALL "SYSTEM"' in found[0].snippet


def test_call_system_with_non_literal_not_from_input_is_medium():
    found = scan_source(prog('CALL "SYSTEM" USING WS-CMD.'), "t.cob")
    assert [(f.rule_id, f.severity) for f in found] == [("COB-CMD-001", "medium")]


def test_call_system_with_literal_is_low_and_other_calls_are_not_reported():
    found = scan_source(prog('CALL "SYSTEM" USING "date".\nCALL "SUBPROG" USING WS-CMD.'), "t.cob")
    assert [(f.rule_id, f.severity) for f in found] == [("COB-CMD-002", "low")]
    assert ids(prog('CALL "CBL_EXEC" USING BY REFERENCE WS-CMD.')) == ["COB-CMD-001"]


# -- file names from input -----------------------------------------------------------------------------
def test_dynamic_assign_from_accept_is_reported_at_the_open():
    src = prog("""
        ACCEPT WS-FNAME.
        OPEN INPUT DYN-FILE.
        OPEN INPUT FIX-FILE.
    """)
    found = scan_source(src, "t.cob")
    assert [(f.rule_id, f.cwe) for f in found] == [("COB-PATH-001", "CWE-22")]
    assert "OPEN INPUT DYN-FILE" in found[0].snippet


def test_dynamic_assign_tainted_through_move_and_string():
    assert ids(prog("""
        ACCEPT WS-USER.
        MOVE WS-USER TO WS-OTHER.
        STRING "DATA-" WS-OTHER DELIMITED BY SPACE INTO WS-FNAME.
        OPEN OUTPUT DYN-FILE.
    """)) == ["COB-PATH-001"]


def test_dynamic_assign_from_program_constant_is_not_reported():
    assert ids(prog("""
        ACCEPT WS-USER.
        MOVE "REPORT.DAT" TO WS-FNAME.
        OPEN INPUT DYN-FILE.
    """)) == []


def test_accept_from_date_is_not_input():
    assert ids(prog("""
        ACCEPT WS-FNAME FROM DATE.
        OPEN INPUT DYN-FILE.
    """)) == []


def test_file_name_read_from_another_file_counts_as_input():
    assert ids(prog("""
        OPEN INPUT FIX-FILE.
        READ FIX-FILE.
        MOVE FIX-REC TO WS-FNAME.
        OPEN INPUT DYN-FILE.
    """)) == ["COB-PATH-001"]


# -- SQL ----------------------------------------------------------------------------------------------
def test_sql_built_by_string_and_execute_immediate():
    found = scan_source(prog("""
        ACCEPT WS-USER.
        STRING "SELECT * FROM ACCT WHERE NAME = '" WS-USER "'"
            DELIMITED BY SIZE INTO WS-SQL.
        EXEC SQL EXECUTE IMMEDIATE :WS-SQL END-EXEC.
    """), "t.cob")
    assert [(f.rule_id, f.cwe, f.severity) for f in found] == [
        ("COB-SQL-002", "CWE-89", "high"), ("COB-SQL-001", "CWE-89", "high")]


def test_sql_prepare_from_host_variable_and_static_sql():
    assert ids(prog("EXEC SQL PREPARE S1 FROM :WS-SQL END-EXEC.")) == ["COB-SQL-001"]
    assert ids(prog("""
        ACCEPT WS-USER.
        EXEC SQL SELECT NAME INTO :WS-OTHER FROM ACCT WHERE ID = :WS-USER END-EXEC.
    """)) == []                                              # host variables are bound, not concatenated
    assert ids(prog("""
        STRING "SELECT * FROM ACCT" DELIMITED BY SIZE INTO WS-SQL.
    """)) == []


# -- DISPLAY of sensitive items ---------------------------------------------------------------------------
def test_display_of_sensitive_item():
    found = scan_source(prog('DISPLAY "PW=" WS-DB-PASSWORD.\nDISPLAY "PASSWORD OK " WS-USER.'), "t.cob")
    assert [(f.rule_id, f.cwe, f.severity) for f in found] == [("COB-LOG-001", "CWE-532", "medium")]


# -- arithmetic ----------------------------------------------------------------------------------------------
def test_money_arithmetic_without_size_error_is_info_only():
    found = scan_source(prog("""
        ADD WS-AMT TO WS-BALANCE.
        ADD WS-AMT TO WS-BALANCE ON SIZE ERROR DISPLAY "OVERFLOW" END-ADD.
        COMPUTE WS-BALANCE = WS-BALANCE * 2.
        COMPUTE WS-BALANCE = WS-BALANCE * 2
            ON SIZE ERROR DISPLAY "OVERFLOW"
        END-COMPUTE.
        ADD 1 TO WS-COUNT.
        MULTIPLY WS-N BY WS-COUNT GIVING WS-AMT.
    """), "t.cob")
    assert [(f.rule_id, f.cwe, f.severity) for f in found] == [("COB-ARITH-001", "CWE-190", "info")] * 3
    base = HEAD.count("\n") + 2
    assert [f.line - base for f in found] == [1, 3, 8]


# -- subscripts ------------------------------------------------------------------------------------------------
def test_accepted_subscript_without_range_check():
    found = scan_source(prog("""
        ACCEPT WS-IDX.
        MOVE "X" TO WS-ENT(WS-IDX).
    """), "t.cob")
    assert [(f.rule_id, f.cwe, f.severity) for f in found] == [("COB-IDX-001", "CWE-129", "info")]


def test_accepted_subscript_with_range_check_or_not_from_input():
    assert ids(prog("""
        ACCEPT WS-IDX.
        IF WS-IDX >= 1 AND WS-IDX <= 10
            MOVE "X" TO WS-ENT(WS-IDX)
        END-IF.
    """)) == []
    assert ids(prog("""
        PERFORM VARYING WS-N FROM 1 BY 1 UNTIL WS-N > 10
            MOVE "X" TO WS-ENT(WS-N)
        END-PERFORM.
    """)) == []
    assert ids(prog("""
        ACCEPT WS-IDX.
        MOVE WS-USER(1:WS-IDX) TO WS-OTHER.
    """)) == []                                              # reference modification, not a table


# -- files ---------------------------------------------------------------------------------------------------------
def test_fixture_programs(fx):
    clean = scan_file(fx("clean", "orig", "PAYROLL.cob"))
    assert clean == []
    vuln = scan_file(fx("vuln", "orig", "REPORT.cob"))
    assert sorted({f.cwe for f in vuln}) == ["CWE-22", "CWE-532", "CWE-78", "CWE-798"]
    assert all(f.file.endswith("REPORT.cob") and f.line > 0 and f.snippet for f in vuln)


def test_non_utf8_bytes_do_not_break_the_scan(tmp_path):
    path = tmp_path / "sjis.cob"
    path.write_bytes(prog('DISPLAY "X" WS-DB-PASSWORD.').encode("ascii").replace(b'"X"', b'"\x93\xfa\x96\x7b"'))
    assert [f.rule_id for f in scan_file(str(path))] == ["COB-LOG-001"]
    assert cobol_checks.COBOL_EXTENSIONS == (".cob", ".cbl", ".cobol", ".cpy")
