"""Byte lengths and offsets computed by the front end vs. the real compiler.

A probe program is generated from the sample's own DATA DIVISION.  For every
uniquely named item it prints LENGTH OF, then marks the item's bytes with "#"
inside its record (reference modification makes any item alphanumeric) and
counts the bytes before the mark (= offset) and the marked bytes (= length).
Subscripted items are probed at the first and the last occurrence, which checks
the strides.
"""
import collections
import subprocess

import pytest

from toride.migrate.cobol import parse_file, parse_source

from cobol_fe_util import compile_cobol, need_cobc, sample, wrap


def _probe_cases(prog):
    counts = collections.Counter(it.name for it in prog.items)
    cases = []
    for it in prog.items:
        if it.is_filler or counts[it.name] > 1 or it.section == "SPECIAL":
            continue
        root = it          # the item's own 01 (shares the buffer of it.record)
        while root.parent is not None:
            root = prog.items[root.parent]
        variants = [[1] * len(it.dims)]
        if it.dims:
            variants.append([d.count for d in it.dims])
        for subs in variants:
            off = it.offset + sum((s - 1) * d.stride for s, d in zip(subs, it.dims))
            cases.append((it, root, subs, off))
    return cases


def _probe_source(path, cases):
    src = open(path, encoding="latin-1").read()
    head = src[:src.upper().index("       PROCEDURE DIVISION")]
    out = [head,
           "       01  ZZ-OFF PIC 9(5).\n",
           "       01  ZZ-LEN PIC 9(5).\n",
           "       PROCEDURE DIVISION.\n"]
    for it, root, subs, _ in cases:
        ref = it.name + (" (" + " ".join(map(str, subs)) + ")" if subs else "")
        out.append(f"           DISPLAY LENGTH OF {it.name}.\n")
        if root.category != "group":
            out.append("           DISPLAY \"-\".\n")
            continue
        out.append(f"           MOVE ALL \".\" TO {root.name} (1:).\n")
        out.append(f"           MOVE ALL \"#\" TO {ref} (1:).\n")
        out.append("           MOVE 0 TO ZZ-OFF ZZ-LEN.\n")
        out.append(f"           INSPECT {root.name} TALLYING ZZ-OFF\n")
        out.append("               FOR CHARACTERS BEFORE INITIAL \"#\"\n")
        out.append("               ZZ-LEN FOR ALL \"#\".\n")
        out.append("           DISPLAY ZZ-OFF \" \" ZZ-LEN.\n")
    out.append("           STOP RUN.\n")
    return "".join(out)


@pytest.mark.parametrize("name", ["layout.cob", "files.cob", "search.cob"])
def test_lengths_and_offsets_match_cobc(name, tmp_path):
    need_cobc()
    prog = parse_file(sample(name))
    cases = _probe_cases(prog)
    assert cases
    src = tmp_path / "probe.cob"
    src.write_text(_probe_source(sample(name), cases), encoding="latin-1")
    r = compile_cobol(str(src), str(tmp_path / "probe"))
    assert r.returncode == 0, r.stderr
    out = subprocess.run([str(tmp_path / "probe")], capture_output=True, text=True,
                         cwd=tmp_path, timeout=60).stdout.split("\n")
    lines = iter(out)
    checked = 0
    for it, root, subs, off in cases:
        assert int(next(lines)) == it.length, f"LENGTH OF {it.name}"
        probe = next(lines)
        if probe == "-":
            continue
        got_off, got_len = map(int, probe.split())
        assert (got_off, got_len) == (off, it.length), f"{it.name} {subs}"
        checked += 1
    assert checked > len(cases) // 2


def test_layout_numbers():
    prog = parse_file(sample("layout.cob"))
    by = {it.name: it for it in prog.items if not it.is_filler}
    sizes = {"N-B1": 1, "N-B2": 1, "N-B4": 2, "N-B9": 4, "N-B10": 8, "N-B18": 8,
             "N-P1": 1, "N-P4": 3, "N-P7": 4, "N-TSEP": 4, "N-LSEP": 5, "N-LEAD": 3,
             "N-G1": 2, "N-G2": 4, "N-S1": 3, "N-S2": 2,
             "E-CR": 12, "E-DB": 8, "E-FLOAT": 11}
    for name, size in sizes.items():
        assert by[name].length == size, name
    assert by["N-G1"].usage == "COMP" and by["N-GRP"].usage == "DISPLAY"
    assert by["N-S1"].sign_separate and not by["N-S1"].sign_leading
    assert not by["N-S2"].sign_separate          # unsigned: SIGN clause has no effect
    assert by["N-LSEP"].sign_leading and by["N-LSEP"].sign_separate
    assert by["N-LEAD"].sign_leading and not by["N-LEAD"].sign_separate
    assert by["N-P7"].usage == "COMP-3" and (by["N-P7"].digits, by["N-P7"].scale) == (7, 2)
    assert by["N-SDISP"].value.value == "-123.45" and by["N-SDISP"].signed


def test_categories_and_pictures():
    prog = parse_file(sample("layout.cob"))
    by = {it.name: it for it in prog.items if not it.is_filler}
    cat = {"T-X": "alphanumeric", "T-A": "alphabetic", "T-XA": "alphanumeric",
           "N-DISP": "numeric", "E-Z": "numeric-edited", "E-DATE": "numeric-edited",
           "E-B": "numeric-edited", "E-AE": "alphanumeric-edited",
           "E-AE2": "alphanumeric-edited", "W-TEXT": "group", "E-PLUS": "numeric-edited"}
    for name, c in cat.items():
        assert by[name].category == c, name
    assert by["E-CR"].pic == "Z(3),ZZ9.99CR"
    assert by["E-CR"].pic_expanded == "ZZZ,ZZ9.99CR"
    assert (by["E-CR"].digits, by["E-CR"].scale, by["E-CR"].signed) == (8, 2, True)
    assert (by["E-FLOAT"].digits, by["E-FLOAT"].scale) == (7, 2)
    assert (by["E-PLUS"].digits, by["E-PLUS"].scale) == (3, 0)
    assert (by["E-Z"].digits, by["E-Z"].signed) == (7, False)
    assert by["T-JUST"].justified_right and by["T-JUST2"].justified_right
    assert by["E-BWZ"].blank_when_zero and by["E-BWZ2"].blank_when_zero
    assert by["T-HI"].value.name == "HIGH-VALUE" and by["T-LO"].value.name == "LOW-VALUE"
    assert by["T-Q"].value.name == "QUOTE" and by["T-Z"].value.name == "ZERO"
    assert by["T-HEX"].value.value == "AB"
    fillers = [it for it in prog.items if it.is_filler]
    assert len(fillers) == 2 and all(f.name == "FILLER" for f in fillers)
    assert fillers[1].value.kind == "Figurative" and fillers[1].value.literal == "*"


def test_occurs_redefines_conditions():
    prog = parse_file(sample("layout.cob"))
    by = {it.name: it for it in prog.items if not it.is_filler}
    cell = by["TB-CELL"]
    row, col = by["TB-ROW"], by["TB-COL"]
    assert row.occurs == 3 and col.occurs == 4 and cell.occurs == 0
    assert [(d.count, d.stride, d.item) for d in cell.dims] == \
        [(3, row.length, row.id), (4, col.length, col.id)]
    assert col.length == 3 and row.length == 2 + 4 * 3 + 1
    assert row.indexes == ["RX"] and col.indexes == ["CX", "CX2"]
    assert by["TB-TAIL"].offset == row.offset + 2 + 12
    assert [k.name for k in by["TB-SORTED"].keys] == ["TS-CODE"]
    assert by["TB-SORTED"].keys[0].item == by["TS-CODE"].id
    flag = by["TB-FLAG"]
    assert [c.name for c in flag.conditions] == ["TB-ON", "TB-OFF"]
    assert [v.low.value for v in flag.conditions[1].values] == ["N", " "]
    # REDEFINES
    assert by["R-DATE-X"].redefines == by["R-DATE"].id
    assert by["R-DATE-C"].redefines == by["R-DATE"].id
    assert by["R-DATE-X"].offset == by["R-DATE"].offset == 0
    assert by["R-MONTH"].offset == 4 and by["R-AFTER"].offset == 8
    assert by["R-P2"].offset == by["R-P1"].offset and by["R-P3"].offset == 15
    assert by["W-REDEF"].length == 16
    whole, halves = by["W-WHOLE"], by["W-HALVES"]
    assert halves.redefines == whole.id and halves.record == whole.id
    assert by["W-HALF2"].record == whole.id and by["W-HALF2"].offset == 6
    assert whole.id in prog.records and halves.id not in prog.records
    assert whole.storage_length == 12 and halves.storage_length == 0
    # 88 levels
    grade = by["C-GRADE"]
    c = {cn.name: cn for cn in grade.conditions}
    assert [(v.low.value, v.high.value if v.high else None) for v in c["C-PASS"].values] \
        == [("60", "89"), ("95", None)]
    assert [(v.low.value, v.high.value) for v in c["C-TOP"].values] == \
        [("90", "94"), ("96", "99")]
    assert by["C-BLANK"].conditions[0].values[0].low.name == "SPACE"
    # qualification
    main = prog.sections[0].paragraphs[0]
    d = main.statements[0]
    ids = [x.item for x in d.items if x.kind == "Ref"]
    assert [prog.items[prog.items[i].parent].name for i in ids] == ["W-DUP-A", "W-DUP-B"]
    d = main.statements[1]
    refs = [x for x in d.items if x.kind == "Ref"]
    assert [prog.items[r.item].value.value for r in refs] == ["AAAA", "BBBB"]
    # subscripts
    disp = main.statements[5]
    assert [s.kind for s in disp.items[0].subscripts] == ["IndexRef", "IndexRef"]
    assert disp.items[2].subscripts[1].kind == "BinOp"
    # RETURN-CODE
    rc = prog.items[prog.return_code]
    assert (rc.name, rc.length, rc.usage, rc.section) == ("RETURN-CODE", 4, "COMP", "SPECIAL")


def test_fd_records_share_one_buffer():
    prog = parse_file(sample("files.cob"))
    by = {it.name: it for it in prog.items if not it.is_filler}
    f = prog.file("IN-FILE")
    assert f.assign == "INPUT.DAT" and f.organization == "LINE SEQUENTIAL"
    assert prog.items[f.status.item].name == "WS-IN-STATUS"
    assert f.records == [by["IN-REC"].id, by["IN-ALT"].id]
    assert f.record_length == 30
    assert by["IN-ALT"].record == by["IN-REC"].id and by["IN-REST"].record == by["IN-REC"].id
    assert by["IN-REC"].storage_length == 30 and by["IN-REC"].length == 21
    assert by["IN-ALT"].id not in prog.records
    assert by["IN-REC"].file == "IN-FILE" and by["IN-ID"].file is None
    out = prog.file("OUT-FILE")
    assert out.optional and out.assign == "OUTPUT.DAT"
    assert prog.items[out.status.item].name == "WS-OUT-STATUS"
    assert prog.file("LOG-FILE").organization == "LINE SEQUENTIAL"


def test_data_errors():
    from toride.migrate.cobol import ParseError, UnsupportedFeature
    def data(lines):
        return wrap("           STOP RUN.\n", lines)
    for bad, exc in [
        ("       01 A PIC 9 COMP-5.\n", UnsupportedFeature),
        ("       01 A COMP-1.\n", UnsupportedFeature),
        ("       01 A PIC 9(4)PP.\n", UnsupportedFeature),
        ("       01 A.\n          05 B PIC X OCCURS 1 TO 5 DEPENDING ON C.\n"
         "       01 C PIC 9.\n", UnsupportedFeature),
        ("       01 A.\n          05 B PIC X.\n       66 C RENAMES B.\n",
         UnsupportedFeature),
        ("       78 A VALUE 1.\n", UnsupportedFeature),
        ("       01 A PIC X SYNC.\n", UnsupportedFeature),
        ("       01 A.\n        05 B OCCURS 2.\n         10 C OCCURS 2.\n"
         "          15 D PIC X OCCURS 2.\n", UnsupportedFeature),
        ("       01 A.\n", ParseError),
        ("       01 A PIC 9Q.\n", UnsupportedFeature),
        ("       01 A PIC X.\n       01 B REDEFINES ZZ PIC X.\n", ParseError),
    ]:
        with pytest.raises(exc):
            parse_source(data(bad))
