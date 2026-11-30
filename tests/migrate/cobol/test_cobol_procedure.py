"""Structure of the procedure-division IR."""
import pytest

from toride.migrate.cobol import ParseError, UnsupportedFeature, ir, parse_file, parse_source

from cobol_fe_util import sample, wrap

DATA = ("       01 A PIC 9(3).\n       01 B PIC 9(3).\n       01 C PIC 9(3).\n"
        "       01 X PIC X(5).\n"
        "       01 F PIC X.\n          88 F-ON VALUE \"Y\".\n")


def s(node):
    """Compact text form of expressions / conditions for assertions."""
    k = node.kind
    if k == "NumLit":
        return node.value
    if k == "StrLit":
        return repr(node.value)
    if k == "Figurative":
        return node.name
    if k == "Ref":
        t = node.name
        if node.subscripts:
            t += "[" + ",".join(s(x) for x in node.subscripts) + "]"
        if node.refmod_start is not None:
            t += "(" + s(node.refmod_start) + ":" + \
                 (s(node.refmod_length) if node.refmod_length is not None else "") + ")"
        return t
    if k == "IndexRef":
        return node.name
    if k == "BinOp":
        return f"({s(node.left)} {node.op} {s(node.right)})"
    if k == "UnaryOp":
        return f"(-{s(node.operand)})"
    if k == "FuncCall":
        return node.name + "(" + ",".join(s(a) for a in node.args) + ")"
    if k == "Relation":
        return f"{s(node.left)} {node.op} {s(node.right)}"
    if k == "ClassCond":
        return f"{s(node.operand)} {'!' if node.negated else ''}{node.cls}"
    if k == "SignCond":
        return f"{s(node.operand)} {'!' if node.negated else ''}{node.sign}"
    if k == "CondNameRef":
        return "88:" + node.name
    if k == "And":
        return "(" + " AND ".join(s(x) for x in node.operands) + ")"
    if k == "Or":
        return "(" + " OR ".join(s(x) for x in node.operands) + ")"
    if k == "Not":
        return "NOT " + s(node.operand)
    raise AssertionError(k)


def stmts(body, data=DATA):
    prog = parse_source(wrap(body, data))
    return [st for sec in prog.sections for p in sec.paragraphs for st in p.statements]


def cond(text):
    return s(stmts(f"           IF {text} CONTINUE.\n")[0].cond)


def para(prog, name):
    for sec in prog.sections:
        for p in sec.paragraphs:
            if p.name == name:
                return p
    raise KeyError(name)


# ------------------------------------------------------------------ conditions
@pytest.mark.parametrize("src,want", [
    ("A = 1 OR 2 OR 3", "(A = 1 OR A = 2 OR A = 3)"),
    ("A = 2 OR > 0 AND < 5", "(A = 2 OR (A > 0 AND A < 5))"),
    ("A NOT = 2 AND 3", "(A <> 2 AND A <> 3)"),
    ("A = 1 AND NOT B", "(A = 1 AND NOT A = B)"),
    ("A = 2 OR NOT > 0", "(A = 2 OR A <= 0)"),
    ("A > B AND C", "(A > B AND A > C)"),
    ("A = B OR C = 1 OR 2", "(A = B OR C = 1 OR C = 2)"),
    ("A = 1 OR F-ON", "(A = 1 OR 88:F-ON)"),
    ("A = 1 OR B + 1", "(A = 1 OR A = (B + 1))"),
    ("NOT (A = 2 OR B = 3) AND NOT A > B", "(NOT (A = 2 OR B = 3) AND NOT A > B)"),
    ("(A + B) * 2 = C * 2 OR A + B < C - 1",
     "(((A + B) * 2) = (C * 2) OR (A + B) < (C - 1))"),
    ("A IS NOT GREATER THAN B", "A <= B"),
    ("A GREATER THAN OR EQUAL TO B", "A >= B"),
    ("A LESS OR EQUAL B", "A <= B"),
    ("A NOT LESS THAN B", "A >= B"),
    ("A EQUALS B", "A = B"),
    ("A IS NOT EQUAL TO B", "A <> B"),
    ("A <> B", "A <> B"),
    ("X IS NOT NUMERIC", "X !NUMERIC"),
    ("X ALPHABETIC-UPPER", "X ALPHABETIC-UPPER"),
    ("A IS ZERO", "A ZERO"),
    ("A NOT POSITIVE", "A !POSITIVE"),
    ("A = ZERO", "A = ZERO"),
    ("A IS NEGATIVE OR F-ON AND NOT F-ON", "(A NEGATIVE OR (88:F-ON AND NOT 88:F-ON))"),
    ("X (1:1) = \"H\" AND X (2:) NOT = SPACES", "(X(1:1) = 'H' AND X(2:) <> SPACE)"),
    ("A > 1 AND (B > 2 OR C > 3)", "(A > 1 AND (B > 2 OR C > 3))"),
    ("- A + 2 ** 3 ** 2 * B > 0", "((-A) + ((2 ** (3 ** 2)) * B)) > 0"),
    ("A - 1 - 2 = -3", "((A - 1) - 2) = -3"),
    ("FUNCTION MOD (A 3) = 0", "MOD(A,3) = 0"),
])
def test_conditions(src, want):
    assert cond(src) == want


def test_condition_errors():
    with pytest.raises(ParseError):
        cond("A = ")
    with pytest.raises(ParseError):
        cond("NOSUCH = 1")
    with pytest.raises(ParseError):
        cond("A")


# ------------------------------------------------------------ sentences and IF
def test_period_terminates_nested_if():
    st = stmts("           IF A = 1 MOVE 1 TO B IF B = 1 MOVE 2 TO C ELSE MOVE 3 TO C.\n"
               "           MOVE 4 TO A.\n")
    assert [x.kind for x in st] == ["If", "Move"]
    outer = st[0]
    assert [x.kind for x in outer.then] == ["Move", "If"] and outer.else_ is None
    inner = outer.then[1]
    assert s(inner.then[0].source) == "2" and s(inner.else_[0].source) == "3"


def test_end_if_and_period_forms_agree():
    a = stmts("           IF A = 1 IF B = 2 MOVE 1 TO C ELSE MOVE 2 TO C END-IF\n"
              "           ELSE MOVE 3 TO C END-IF.\n")
    b = stmts("           IF A = 1 IF B = 2 MOVE 1 TO C ELSE MOVE 2 TO C\n"
              "           END-IF ELSE MOVE 3 TO C.\n")

    def strip(d):
        if isinstance(d, dict):
            return {k: strip(v) for k, v in d.items() if k != "line"}
        if isinstance(d, list):
            return [strip(x) for x in d]
        return d
    assert strip(a[0].to_dict()) == strip(b[0].to_dict())
    assert s(a[0].else_[0].source) == "3"
    assert s(a[0].then[0].else_[0].source) == "2"


def test_sentences_and_next_sentence():
    prog = parse_file(sample("control.cob"))
    p = para(prog, "IF-TESTS")
    last = p.sentences[-1]
    assert [x.kind for x in last.statements] == ["If", "Display"]
    assert last.statements[0].then[0].kind == "Continue"
    assert last.statements[0].else_[0].kind == "NextSentence"
    prev = p.sentences[-2].statements[0]
    assert prev.then[0].kind == "NextSentence" and prev.else_[0].kind == "Display"
    # deep classic nesting closed by one period
    nest = p.sentences[2].statements[0]
    assert nest.else_[0].kind == "If" and nest.else_[0].else_[0].kind == "If"
    assert nest.else_[0].else_[0].else_[0].items[0].value == "NONE"


def test_sections_and_paragraphs():
    prog = parse_file(sample("control.cob"))
    assert [sec.name for sec in prog.sections] == \
        ["MAIN-SECTION", "SUB-SECTION", "END-SECTION"]
    assert [p.name for p in prog.sections[0].paragraphs] == \
        ["MAIN-PARA", "IF-TESTS", "EVAL-TESTS", "PERFORM-TESTS", "EXIT-TESTS",
         "STEP-1", "STEP-2", "STEP-3", "STEP-EXIT"]
    main = para(prog, "MAIN-PARA").statements
    assert main[0].target == ir.ProcRef("IF-TESTS", False, "MAIN-SECTION")
    assert main[3].target == ir.ProcRef("SUB-SECTION", True, None)
    assert main[4].thru.name == "STEP-3" and main[4].times is None
    assert main[5].thru.name == "STEP-2" and s(main[5].times) == "2"
    assert main[6].kind == "GoTo" and main[6].target.section == "END-SECTION"
    fin = para(prog, "FINISH").statements
    assert fin[1].kind == "Move" and fin[1].targets[0].item == prog.return_code
    assert fin[2].kind == "StopRun" and fin[2].returning is None
    assert para(prog, "STEP-EXIT").statements[0].what == "EXIT"
    assert para(prog, "EXIT-TESTS").statements[0].then[0].what == "PARAGRAPH"
    assert para(prog, "SUB-1").statements[1].then[0].what == "SECTION"


def test_no_sections_and_leading_statements():
    prog = parse_source(wrap("           DISPLAY \"A\".\n       P1.\n           DISPLAY \"B\".\n"
                             "       P2.\n"))
    assert len(prog.sections) == 1 and prog.sections[0].name is None
    assert [p.name for p in prog.sections[0].paragraphs] == [None, "P1", "P2"]
    assert prog.sections[0].paragraphs[2].sentences == []


def test_duplicate_paragraph_names_resolve_by_section():
    body = ("       S1 SECTION.\n       P.\n           PERFORM Q.\n       Q.\n           EXIT.\n"
            "       S2 SECTION.\n       P.\n           PERFORM Q.\n           PERFORM Q OF S1.\n"
            "       Q.\n           EXIT.\n")
    prog = parse_source(wrap(body))
    a = prog.sections[0].paragraphs[0].statements[0]
    b, c = prog.sections[1].paragraphs[0].statements
    assert (a.target.section, b.target.section, c.target.section) == ("S1", "S2", "S1")


# ------------------------------------------------------------------- PERFORM
def test_perform_forms():
    prog = parse_file(sample("control.cob"))
    st = para(prog, "PERFORM-TESTS").statements
    assert st[0].target.name == "STEP-1" and st[0].body is None
    assert s(st[1].times) == "3" and s(st[2].times) == "N"
    assert s(st[4].until) == "I >= 3" and not st[4].test_after
    assert st[6].test_after and not st[7].test_after
    v = st[8].varying
    assert len(v) == 1 and (s(v[0].var), s(v[0].start), s(v[0].step), s(v[0].until)) == \
        ("I", "1", "1", "I > 3")
    assert st[9].test_after and s(st[9].varying[0].step) == "-2"
    assert [s(x.var) for x in st[10].varying] == ["I", "J"]
    inline = st[11]
    assert inline.target is None and s(inline.times) == "2" and len(inline.body) == 1
    assert s(st[12].times) == "N" and st[12].body[0].kind == "Add"
    assert s(st[13].until) == "K > 10" and st[14].test_after
    loop = st[15]
    assert loop.body[0].then[0].what == "PERFORM CYCLE"
    assert loop.body[1].then[0].what == "PERFORM"
    nested = st[16]
    assert len(nested.varying) == 2 and nested.body[0].kind == "Perform"
    assert st[17].target.name == "EXIT-TESTS"


# ------------------------------------------------------------------ EVALUATE
def test_evaluate_forms():
    prog = parse_file(sample("control.cob"))
    ev = para(prog, "EVAL-TESTS").statements
    e = ev[0]
    assert [x.mode for x in e.subjects] == ["expr"] and s(e.subjects[0].value) == "A"
    assert [len(w.alternatives) for w in e.whens] == [1, 2, 1, 1]
    assert [s(a[0].value) for a in e.whens[1].alternatives] == ["2", "3"]
    rng = e.whens[2].alternatives[0][0]
    assert (s(rng.value), s(rng.high), rng.negated) == ("4", "6", False)
    assert e.whens[3].alternatives[0][0].negated
    assert e.other[0].items[0].value == "OTHER"
    t = ev[1]
    assert t.subjects[0].mode == "true"
    assert [w.alternatives[0][0].mode for w in t.whens] == ["cond"] * 3
    assert s(t.whens[2].alternatives[0][0].value) == "(A = 1 AND B = 2)"
    assert t.other[0].kind == "Continue"
    a = ev[2]
    assert [x.mode for x in a.subjects] == ["expr", "expr", "true"]
    first = a.whens[0].alternatives[0]
    assert [o.mode for o in first] == ["value", "value", "cond"]
    assert s(first[1].high) == "3" and s(first[2].value) == "C = 3"
    assert [[o.mode for o in alt] for alt in a.whens[1].alternatives] == \
        [["value", "any", "any"], ["any", "value", "cond"]]
    assert s(ev[3].subjects[0].value) == "(A + B)"
    assert s(ev[3].whens[1].alternatives[0][0].high) == "(C + 5)"
    assert ev[3].other is None
    m = ev[4]
    assert [x.mode for x in m.subjects] == ["expr", "cond"]
    assert [o.mode for o in m.whens[0].alternatives[0]] == ["value", "false"]
    assert m.whens[1].alternatives[0][0].value.name == "SPACE"
    assert ev[5].subjects[0].mode == "false"
    assert [x.kind for x in ev[6].whens[0].body] == ["If", "Evaluate"]


# ---------------------------------------------------------------- arithmetic
def test_arithmetic_forms():
    prog = parse_file(sample("arith.cob"))
    st = para(prog, "MAIN-PARA").statements
    add = [x for x in st if x.kind == "Add"]
    assert [s(o) for o in add[1].operands] == ["A", "B"] and not add[1].giving
    assert [s(t.ref) for t in add[1].targets] == ["C", "D"]
    assert add[2].giving and [s(o) for o in add[2].operands] == ["A", "B", "10"]
    assert add[3].giving and [s(o) for o in add[3].operands] == ["A", "B"]
    assert [(s(t.ref), t.rounded) for t in add[3].targets] == [("C", True), ("D", False)]
    assert [t.rounded for t in add[4].targets] == [True, True]
    assert add[5].on_size_error[0].kind == "Display"
    assert add[5].not_on_size_error[0].items[0].value == "ADD OK"
    assert add[6].on_size_error and add[6].not_on_size_error is None
    assert add[0].on_size_error is None
    sub = [x for x in st if x.kind == "Subtract"]
    assert not sub[1].giving and sub[1].minuend is None
    assert [s(o) for o in sub[1].operands] == ["A", "B"]
    assert sub[2].giving and s(sub[2].minuend) == "B" and sub[2].targets[0].rounded
    assert s(sub[3].minuend) == "10" and [s(t.ref) for t in sub[3].targets] == ["D", "Q"]
    assert sub[3].not_on_size_error and sub[3].on_size_error is None
    mul = [x for x in st if x.kind == "Multiply"]
    assert (s(mul[0].left), mul[0].right, mul[0].giving) == ("2", None, False)
    assert (s(mul[1].left), s(mul[1].right), mul[1].giving) == ("A", "B", True)
    assert [(s(t.ref), t.rounded) for t in mul[2].targets] == [("C", True), ("D", False)]
    assert (s(mul[3].left), s(mul[3].right)) == ("1.5", "3")
    div = [x for x in st if x.kind == "Divide"]
    assert (div[0].dividend, s(div[0].divisor), div[0].giving) == (None, "2", False)
    assert [(s(t.ref), t.rounded) for t in div[1].targets] == [("D", True), ("Q", False)]
    assert (s(div[2].dividend), s(div[2].divisor), s(div[2].remainder)) == ("17", "5", "R")
    assert (s(div[3].dividend), s(div[3].divisor), s(div[3].remainder)) == ("17", "5", "R")
    assert div[3].targets[0].rounded
    assert len(div[4].targets) == 2 and div[4].remainder is None
    assert s(div[5].divisor) == "ZERO" and div[5].on_size_error and div[5].not_on_size_error
    comp = [x for x in st if x.kind == "Compute"]
    assert s(comp[1].expr) == "(((A + B) * 2) - (A / 3))" and comp[1].targets[0].rounded
    assert [s(t.ref) for t in comp[2].targets] == ["D", "Q"]
    assert s(comp[2].expr) == "(2 ** (3 ** 2))"
    assert s(comp[3].expr) == "(-3 ** 2)"          # NumLit -3 raised to 2 (= 9 in cobc)
    assert comp[3].expr.left.kind == "NumLit" and comp[3].expr.left.signed
    assert s(comp[4].expr) == "((-A) + B)"
    assert comp[5].on_size_error and comp[5].not_on_size_error
    assert s(comp[7].targets[0].ref) == "T-N[(I + 1)]"
    assert s(comp[7].expr) == "((T-N[I] * T-N[1]) + BIN)"
    names = [n.name for n in ir.walk(comp[8]) if n.kind == "FuncCall"]
    assert names == ["MOD", "REM", "INTEGER", "INTEGER-PART", "MAX", "MIN", "ABS",
                     "LENGTH", "NUMVAL"]
    lit = add[4].operands[0]
    assert (lit.value, lit.digits, lit.scale) == ("1.5", 2, 1)


# ------------------------------------------------------------ strings / misc
def test_string_unstring_inspect():
    prog = parse_file(sample("strings.cob"))
    st = para(prog, "MAIN-PARA").statements
    strs = [x for x in st if x.kind == "StringStmt"]
    a = strs[0]
    assert [(s(x.value), x.delimiter and s(x.delimiter)) for x in a.sources] == \
        [("W-FIRST", "SPACE"), ("' '", None), ("W-LAST", "SPACE")]
    assert s(a.into) == "W-FULL" and a.pointer is None and a.on_overflow is None
    b = strs[1]
    assert [s(x.delimiter) for x in b.sources[:2]] == ["' '", "' '"]
    assert [x.delimiter for x in b.sources[2:]] == [None, None]
    assert s(b.pointer) == "W-PTR" and b.on_overflow and b.not_on_overflow
    assert strs[2].sources[0].delimiter is None and strs[2].on_overflow
    assert len(strs[3].sources) == 2 and s(strs[3].pointer) == "W-PTR"
    uns = [x for x in st if x.kind == "Unstring"]
    assert [(s(d.value), d.all) for d in uns[0].delimiters] == [("','", False)]
    u = uns[1]
    assert [(s(d.value), d.all) for d in u.delimiters] == \
        [("','", False), ("';'", True), ("SPACE", True)]
    assert [(s(i.target), i.delimiter_in and s(i.delimiter_in), i.count_in and s(i.count_in))
            for i in u.intos] == [("W-F1", "W-D1", "W-C1"), ("W-F2", "W-D2", "W-C2"),
                                  ("W-F3", None, None)]
    assert s(u.pointer) == "W-PTR" and s(u.tallying) == "W-TALLY"
    assert u.on_overflow and u.not_on_overflow
    assert uns[2].delimiters == [] and len(uns[2].intos) == 3
    ins = [x for x in st if x.kind == "Inspect"]
    assert [(s(t.counter), t.mode, s(t.value)) for t in ins[0].tallying] == \
        [("W-CNT1", "ALL", "'L'")]
    t = ins[1].tallying
    assert [(s(x.counter), x.mode, x.value and s(x.value)) for x in t] == [
        ("W-CNT1", "LEADING", "SPACE"), ("W-CNT2", "CHARACTERS", None),
        ("W-CNT2", "ALL", "'O'"), ("W-CNT2", "ALL", "'0'"), ("W-CNT2", "LEADING", "' '")]
    assert s(t[1].bound.before) == "'W'" and t[1].bound.after is None
    assert t[2].bound.after is None and s(t[3].bound.after) == "'H'"
    assert (s(t[4].bound.before), s(t[4].bound.after)) == ("'X'", "'A'")
    r = ins[3].replacing
    assert [(x.mode, s(x.value), s(x.by)) for x in r] == [
        ("LEADING", "SPACE", "'*'"), ("FIRST", "'O'", "'o'"),
        ("ALL", "'0'", "'#'"), ("ALL", "'1'", "'!'")]
    assert s(r[1].bound.after) == "'W'" and s(r[3].bound.before) == "'3'"
    assert r[2].bound.before is None
    c = ins[4].replacing[0]
    assert (c.mode, c.value, s(c.by), s(c.bound.after)) == ("CHARACTERS", None, "'.'", "'3'")
    assert ins[5].tallying and ins[5].replacing
    assert ins[6].converting and ins[6].converting.bound.before is None
    cv = ins[7].converting
    assert (s(cv.source), s(cv.to), s(cv.bound.after), s(cv.bound.before)) == \
        ("'HE'", "'he'", "'*'", "'W'")


def test_moves_refmod_literals_display():
    prog = parse_file(sample("strings.cob"))
    st = para(prog, "MAIN-PARA").statements
    mv = [x for x in st if x.kind == "Move"]
    assert s(mv[1].source) == "W-FIRST(1:2)"
    assert s(mv[2].source) == "W-FIRST(I:)" and s(mv[2].targets[0]) == "W-SHORT(2:3)"
    assert s(mv[3].source) == "W-TEXT((I + 1):(I * 2))"
    assert s(mv[3].targets[0]) == "W-EL[I](1:(LENGTH(W-F1) - 1))"
    assert s(mv[4].source) == "W-EL[I](2:2)" and s(mv[4].targets[0]) == "W-EL[(I + 1)]"
    assert mv[6].source == ir.Figurative("ALL", "AB")
    assert [s(t) for t in mv[9].targets] == ["W-D2", "W-D1"]
    assert mv[11].source.value == 'IT"S' and mv[12].source.value == 'SINGLE "Q"'
    assert s(mv[13].source) == "UPPER-CASE(W-F3)"
    assert [s(a) for a in mv[17].source.args] == ["W-TEXT", "'LEADING'"]
    assert [s(a) for a in mv[18].source.args] == ["W-TEXT", "'TRAILING'"]
    init = [x for x in st if x.kind == "Initialize"]
    assert [s(t) for t in init[0].targets] == ["W-GRP", "W-NUM"]
    d = [x for x in st if x.kind == "Display"]
    assert len(d[0].items) == 3 and not d[0].no_advancing and d[0].upon == "STDOUT"
    assert d[1].no_advancing and d[2].no_advancing
    assert d[3].items == [ir.Figurative("SPACE")]
    assert d[4].upon == "STDERR" and d[5].upon == "STDOUT"
    assert [x.kind for x in d[6].items[-3:]] == ["Figurative"] * 3
    assert d[6].items[-1].literal == "-"


def test_files_accept_stop():
    prog = parse_file(sample("files.cob"))
    st = para(prog, "MAIN-PARA").statements
    assert st[0].kind == "Accept" and s(st[0].target) == "WS-ANSWER"
    assert st[1].kind == "Accept"
    assert [(f.mode, f.file) for f in st[2].files] == \
        [("INPUT", "IN-FILE"), ("OUTPUT", "OUT-FILE"), ("OUTPUT", "LOG-FILE")]
    assert [x.kind for x in st[3].then] == ["Display", "Move", "StopRun"]
    rd = st[4].body[0]
    assert rd.kind == "Read" and rd.file == "IN-FILE" and rd.into is None
    assert rd.at_end[0].kind == "SetCondition" and rd.at_end[0].conditions[0].name == "AT-EOF"
    assert [x.kind for x in rd.not_at_end] == ["Add", "Perform"]
    reads = [x for x in st if x.kind == "Read"]
    assert s(reads[0].into) == "WS-COPY" and reads[0].not_at_end is None
    assert reads[1].at_end[0].kind == "Continue"
    assert reads[2].at_end is None and reads[2].not_at_end
    assert reads[3].at_end is None and reads[3].not_at_end is None
    wr = [x for x in st if x.kind == "Write"]
    assert (wr[0].file, s(wr[0].record), wr[0].from_) == ("OUT-FILE", "OUT-REC", None)
    assert wr[1].from_.value == "LITERAL LINE"
    assert wr[2].file == "LOG-FILE" and s(wr[2].from_) == "WS-ANSWER"
    cl = [x for x in st if x.kind == "Close"]
    assert cl[0].files == ["IN-FILE"] and cl[2].files == ["OUT-FILE", "LOG-FILE"]
    assert [x for x in st if x.kind == "Open"][2].files[0].mode == "EXTEND"


def test_search_and_set():
    prog = parse_file(sample("search.cob"))
    st = para(prog, "MAIN-PARA").statements
    assert st[0].varying[0].var == ir.IndexRef("IX", prog.items[st[2].table.item].id)
    assert st[0].body[0].kind == "SetIndex" and s(st[0].body[0].targets[0]) == "N"
    se = st[2]
    assert not se.all and se.table.subscripts == [] and se.at_end and len(se.whens) == 2
    assert s(se.whens[0].cond) == "W-CODE[IX] = W-KEY"
    assert s(st[4].varying) == "W-POS" and st[4].whens[0].body[0].kind == "NextSentence"
    assert st[5].all and len(st[5].whens) == 1
    sets = [x for x in st if x.kind == "SetIndex"]
    assert [(x.op, s(x.value)) for x in sets[-5:]] == \
        [("TO", "3"), ("UP", "1"), ("DOWN", "2"), ("TO", "IX"), ("TO", "IY")]
    assert [s(t) for t in sets[-5].targets] == ["IX", "IY"]
    assert st[-1].kind == "StopRun"       # GOBACK


def test_fixed_format():
    prog = parse_file(sample("format.cob"))
    assert prog.program_id == "FORMAT"
    by = {it.name: it for it in prog.items}
    assert "DEBUG-ITEM" not in by
    assert by["LONG-TEXT"].value.value == \
        "This literal is continued onto the next line and keeps every character"
    assert by["W-CONTINUED-NAME"].value.value == "abc"
    assert by["MIXED-CASE"].value.value == "-1.5" and by["MIXED-CASE"].scale == 2
    st = prog.sections[0].paragraphs[0].statements
    assert [x.kind for x in st] == ["Display", "Move", "Move", "If", "Display", "Compute",
                                    "Add", "Display", "Display", "Display", "StopRun"]
    assert st[0].line == 18 and st[3].line == 21 and st[4].line == 22
    assert st[8].items[0].value == "single 'quoted' \"text\""
    assert len(st[7].items) == 2
    assert len(prog.sections[0].paragraphs[0].sentences) == 8


# --------------------------------------------------------------- unsupported
@pytest.mark.parametrize("body,feature", [
    ("           CALL \"SUB\" USING A.\n", "CALL"),
    ("           SORT A.\n", "SORT"),
    ("           IF A = 1 CALL \"X\".\n", "CALL"),
    ("           MOVE CORRESPONDING A TO B.\n", "CORRESPONDING"),
    ("           ACCEPT A FROM DATE.\n", "ACCEPT"),
    ("           ACCEPT A FROM TIME.\n", "ACCEPT"),
    ("           GO TO P1 P2 DEPENDING ON A.\n       P1.\n       P2.\n", "DEPENDING"),
    ("           INITIALIZE A REPLACING NUMERIC DATA BY 1.\n", "INITIALIZE"),
    ("           COMPUTE A = FUNCTION RANDOM.\n", "FUNCTION RANDOM"),
    ("           MOVE FUNCTION CURRENT-DATE TO X.\n", "FUNCTION CURRENT-DATE"),
    ("           ALTER P1 TO PROCEED TO P2.\n", "ALTER"),
    ("           STOP \"X\".\n", "STOP"),
    ("           PERFORM FOREVER CONTINUE END-PERFORM.\n", "FOREVER"),
    ("           ADD 1 TO A ROUNDED MODE IS TRUNCATION.\n", "ROUNDED MODE"),
    ("           DISPLAY A UPON PRINTER.\n", "DISPLAY UPON"),
    ("       DECLARATIVES.\n", "DECLARATIVES"),
    ("           COPY FOO.\n", "COPY"),
    ("           MOVE 1 TO A.\n       COPY TAIL.\n", "COPY"),
])
def test_unsupported_statements(body, feature):
    with pytest.raises(UnsupportedFeature) as e:
        parse_source(wrap(body, DATA))
    assert feature in e.value.feature
    assert e.value.line >= 8


def test_unsupported_environment():
    head = ("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. T.\n"
            "       ENVIRONMENT DIVISION.\n")
    for env in [
        "       INPUT-OUTPUT SECTION.\n       FILE-CONTROL.\n"
        "           SELECT F ASSIGN TO \"F\" ORGANIZATION IS INDEXED\n"
        "               RECORD KEY IS K.\n",
        "       CONFIGURATION SECTION.\n       SPECIAL-NAMES.\n"
        "           DECIMAL-POINT IS COMMA.\n",
    ]:
        with pytest.raises(UnsupportedFeature):
            parse_source(head + env + "       PROCEDURE DIVISION.\n           STOP RUN.\n")
    with pytest.raises(UnsupportedFeature):
        parse_source(head.replace("       ENVIRONMENT DIVISION.\n", "")
                     + "       DATA DIVISION.\n       LINKAGE SECTION.\n       01 A PIC X.\n"
                     + "       PROCEDURE DIVISION USING A.\n           STOP RUN.\n")


@pytest.mark.parametrize("body", [
    "           MOVE 1 TO NOSUCH.\n",
    "           MOVE 1 A.\n",
    "           PERFORM NOWHERE.\n",
    "           IF A = 1.\n",
    "           PERFORM UNTIL A = 1 ADD 1 TO A.\n",
    "           DISPLAY \"unterminated.\n",
    "           ADD 1 TO 2.\n",
    "           FROBNICATE A.\n",
    "           EVALUATE A WHEN 1 ALSO 2 CONTINUE END-EVALUATE.\n",
])
def test_parse_errors(body):
    with pytest.raises(ParseError) as e:
        parse_source(wrap(body, DATA))
    assert e.value.line > 0


def test_ambiguous_and_qualified_names():
    data = ("       01 G1.\n          05 N PIC 9.\n       01 G2.\n          05 N PIC 9.\n")
    with pytest.raises(ParseError) as e:
        parse_source(wrap("           MOVE 1 TO N.\n", data))
    assert "ambiguous" in str(e.value)
    prog = parse_source(wrap("           MOVE N OF G1 TO N IN G2.\n", data))
    mv = prog.sections[0].paragraphs[0].statements[0]
    assert prog.items[mv.source.item].parent == 0
    assert prog.items[prog.items[mv.targets[0].item].parent].name == "G2"
    with pytest.raises(ParseError):
        parse_source(wrap("           MOVE 1 TO N OF G3.\n", data))


def test_subscript_count_is_checked():
    data = "       01 T.\n          05 E PIC 9 OCCURS 3.\n       01 I PIC 9.\n"
    with pytest.raises(ParseError):
        parse_source(wrap("           MOVE 1 TO E.\n", data))
    with pytest.raises(ParseError):
        parse_source(wrap("           MOVE 1 TO E (1 2).\n", data))
    prog = parse_source(wrap("           MOVE 1 TO E (I) (1:1).\n", data))
    ref = prog.sections[0].paragraphs[0].statements[0].targets[0]
    assert s(ref) == "E[I](1:1)"
