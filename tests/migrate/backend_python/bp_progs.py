"""Generators of small COBOL programs for the oracle tests (cobc vs. translation)."""
import random


def _wrap(line, limit):
    res = []
    while len(line) > limit:
        inq = False
        cut = -1
        for i, ch in enumerate(line[:limit]):
            if ch == '"':
                inq = not inq
            elif ch == " " and not inq and i > 0:
                cut = i
        res.append(line[:cut])
        line = "    " + line[cut + 1:]
    res.append(line)
    return res


def program(data, proc, env="", name="T"):
    """Fixed-format program from DATA lines (area A at col 8) and PROCEDURE lines (col 12)."""
    out = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. %s." % name]
    if env:
        out += ["       ENVIRONMENT DIVISION.", "       INPUT-OUTPUT SECTION.", "       FILE-CONTROL."]
        for l in env.strip("\n").split("\n"):
            out += ["           " + x for x in _wrap(l, 61)]
    out.append("       DATA DIVISION.")
    dl = data.strip("\n").split("\n")
    if "SECTION." not in dl[0]:
        out.append("       WORKING-STORAGE SECTION.")
    for l in dl:
        out += ["       " + x for x in _wrap(l, 65)]
    out.append("       PROCEDURE DIVISION.")
    for l in proc.strip("\n").split("\n"):
        if l.startswith("@"):
            out.append("       " + l[1:])
        else:
            out += ["           " + x for x in _wrap(l, 61)]
    return "\n".join(out) + "\n"


NUM_PICS = [
    ("S9(3)V99", ""), ("9(4)", ""), ("S9(5)V9(3)", "COMP-3"), ("S9(4)", "COMP"),
    ("9(2)V9", "COMP-3"), ("S9(3)", "SIGN LEADING SEPARATE"), ("S9(2)V99", "SIGN TRAILING SEPARATE"),
    ("9(3)", "COMP"), ("S9(7)V9(4)", ""), ("9(5)V99", ""), ("S9(9)", "COMP"), ("9", ""),
    ("S9(2)", "SIGN LEADING"), ("S9(10)V99", "COMP"), ("9(6)", "COMP-3"), ("S9(4)V9(5)", "COMP-3"),
    ("S9(2)", "COMP"), ("9(8)V9", "COMP"), ("SV9(4)", ""), ("S9(6)V9(2)", ""),
]
EDIT_TARGETS = ["-(5)9.99", "ZZ,ZZ9.99CR", "+9(4).9", "$$$,$$9.99", "**,**9.99-", "9(3).99"]


def rand_value(rng):
    k = rng.randrange(10)
    if k == 0:
        v = 0.0
    elif k == 1:
        v = rng.choice([1, -1, 0.5, -0.5, 0.0001, -0.0001, 0.005, -0.005, 0.0049, 99, -99, 100, 10])
    elif k == 2:
        v = rng.choice([999999.9999, -999999.9999, 99999, -99999, 9999.99, -9999.5])
    elif k < 6:
        v = round(rng.uniform(-200, 200), rng.choice([0, 1, 2, 4]))
    elif k < 8:
        v = float(rng.randrange(-30, 30))
    else:
        v = round(rng.uniform(-999999, 999999), 4)
    s = "%.4f" % abs(v)
    return ("-" if v < 0 else "+") + s


def arith_program(seed, nstmt=28):
    rng = random.Random(seed)
    data = ["01 IN-A PIC S9(6)V9(4) SIGN LEADING SEPARATE.",
            "01 IN-B PIC S9(6)V9(4) SIGN LEADING SEPARATE.",
            "01 IN-C PIC S9(6)V9(4) SIGN LEADING SEPARATE.",
            "01 WS-CNT PIC 9(4).", "01 KX PIC S9.", "01 GOP."]
    nops = 7
    for i in range(nops):
        pic, usage = rng.choice(NUM_PICS)
        data.append("  05 O%d PIC %s %s." % (i, pic, usage))
    data.append("01 GT.")
    ntg = 8
    for i in range(ntg):
        pic, usage = rng.choice(NUM_PICS)
        data.append("  05 T%d PIC %s %s." % (i, pic, usage))
    for i, pic in enumerate(EDIT_TARGETS):
        data.append("01 E%d PIC %s." % (i, pic))
    proc = ["ACCEPT WS-CNT", "PERFORM WS-CNT TIMES", "ACCEPT IN-A ACCEPT IN-B ACCEPT IN-C"]
    for i in range(nops):
        proc.append("MOVE %s TO O%d" % (rng.choice(["IN-A", "IN-B", "IN-C"]), i))
    proc.append("MOVE IN-B TO KX")
    proc.append('DISPLAY "O[" GOP "]"')

    def opnd():
        r = rng.random()
        if r < 0.7:
            return "O%d" % rng.randrange(nops)
        if r < 0.8:
            return rng.choice(["IN-A", "IN-B"])
        return rng.choice(["1", "2", "0.5", "-3", "100", "0.01", "7", "1.005", "-0.3", "12345", "0"])

    def expr(depth):
        if depth == 0 or rng.random() < 0.3:
            return opnd()
        r = rng.random()
        if r < 0.08:
            return "(%s ** %s)" % (expr(depth - 1), rng.choice(["2", "3", "0", "KX", "KX", "1"]))
        if r < 0.12:
            return "(- %s)" % expr(depth - 1)
        op = rng.choice(["+", "-", "*", "/", "*", "+"])
        return "(%s %s %s)" % (expr(depth - 1), op, expr(depth - 1))

    for k in range(nstmt):
        t = "T%d" % rng.randrange(ntg)
        t2 = "T%d" % rng.randrange(ntg)
        rnd = " ROUNDED" if rng.random() < 0.4 else ""
        se = rng.random() < 0.4
        proc.append("MOVE IN-C TO %s %s" % (t, t2))
        kind = rng.randrange(12)
        giving_t = t
        if kind in (1, 3, 5, 7, 11) and rng.random() < 0.25:
            giving_t = "E%d" % rng.randrange(len(EDIT_TARGETS))
        if kind == 0:
            st, end = "ADD %s TO %s%s" % (opnd(), t, rnd), "END-ADD"
        elif kind == 1:
            st, end = "ADD %s %s GIVING %s%s" % (opnd(), opnd(), giving_t, rnd), "END-ADD"
        elif kind == 2:
            st, end = "SUBTRACT %s FROM %s%s" % (opnd(), t, rnd), "END-SUBTRACT"
        elif kind == 3:
            st, end = "SUBTRACT %s %s FROM %s GIVING %s%s" % (opnd(), opnd(), opnd(), giving_t, rnd), "END-SUBTRACT"
        elif kind == 4:
            st, end = "MULTIPLY %s BY %s%s" % (opnd(), t, rnd), "END-MULTIPLY"
        elif kind == 5:
            st, end = "MULTIPLY %s BY %s GIVING %s%s" % (opnd(), opnd(), giving_t, rnd), "END-MULTIPLY"
        elif kind == 6:
            st, end = "DIVIDE %s INTO %s%s" % (opnd(), t, rnd), "END-DIVIDE"
        elif kind == 7:
            st, end = "DIVIDE %s BY %s GIVING %s%s" % (opnd(), opnd(), giving_t, rnd), "END-DIVIDE"
        elif kind == 8:
            st, end = "DIVIDE %s BY %s GIVING %s%s REMAINDER %s" % (opnd(), opnd(), t, rnd, t2), "END-DIVIDE"
        elif kind == 9:
            st, end = "ADD %s %s TO %s%s %s" % (opnd(), opnd(), t, rnd, t2), "END-ADD"
        else:
            st, end = "COMPUTE %s%s = %s" % (giving_t, rnd, expr(3)), "END-COMPUTE"
        if se:
            st += ' ON SIZE ERROR DISPLAY "SE%d" NOT ON SIZE ERROR DISPLAY "OK%d" %s' % (k, k, end)
        proc.append(st)
        proc.append('DISPLAY "%d " %s " " %s " " %s' % (k, t, t2, giving_t))
    proc.append('DISPLAY "T[" GT "]"')
    proc.append("END-PERFORM")
    proc.append("STOP RUN.")
    return program("\n".join(data), "\n".join(proc))


def arith_stdin(seed, n):
    rng = random.Random(seed * 7919 + 1)
    lines = ["%04d" % n]
    for _ in range(n * 3):
        lines.append(rand_value(rng))
    return ("\n".join(lines) + "\n").encode("ascii")


# ---------------------------------------------------------------- MOVE matrix

MOVE_DATA = """
01 L PIC X(12).
01 LG REDEFINES L.
  05 SG1 PIC 9(4).
  05 SG2 PIC S9(4).
  05 SG3 PIC S9(3) SIGN LEADING SEPARATE.
01 SX3 PIC X(3).
01 SD1 PIC 9(5).
01 SD2 PIC S9(4)V99.
01 SD3 PIC S9(3) SIGN LEADING SEPARATE.
01 SC1 PIC S9(4) COMP.
01 SC2 PIC 9(6)V99 COMP.
01 SP1 PIC S9(5)V99 COMP-3.
01 SP2 PIC 9(3) COMP-3.
01 SE1 PIC -(4)9.99.
01 SE2 PIC ZZ,ZZ9.
01 SE3 PIC $$$9.99CR.
01 SZ1 PIC XXBXX.
01 SGRP.
  05 SGX PIC X(3).
  05 SGN PIC S9(2).
01 GD.
  05 DX5 PIC X(5).
  05 DX15 PIC X(15).
  05 DJ PIC X(6) JUSTIFIED RIGHT.
  05 DA PIC A(4).
  05 DD1 PIC 9(3).
  05 DD2 PIC S9(6)V9(3).
  05 DD3 PIC S9(2)V9 SIGN TRAILING SEPARATE.
  05 DD4 PIC S9(5) SIGN LEADING.
  05 DC1 PIC S9(3) COMP.
  05 DC2 PIC 9(8) COMP.
  05 DC3 PIC S9(4)V99 COMP.
  05 DP1 PIC S9(3)V9 COMP-3.
  05 DP2 PIC 9(6) COMP-3.
  05 DE1 PIC ZZZ,ZZ9.99-.
  05 DE2 PIC $$$9.9.
  05 DE3 PIC +9(3).
  05 DE4 PIC 99/99.
  05 DE5 PIC ZZ9 BLANK WHEN ZERO.
  05 DZ1 PIC XXBXX/X.
  05 DG.
    10 DGX PIC XX.
    10 DGN PIC 99.
"""
_ALNUM_D = ["DX5", "DX15", "DJ", "DZ1"]
_NUM_D = ["DD1", "DD2", "DD3", "DD4", "DC1", "DC2", "DC3", "DP1", "DP2"]
_EDIT_D = ["DE1", "DE2", "DE3", "DE4", "DE5"]
_ALL_D = _ALNUM_D + ["DA"] + _NUM_D + _EDIT_D + ["DG"]
# source -> destinations cobc accepts (and the back end supports)
MOVE_SOURCES = [
    ("L", _ALL_D), ("SX3", _ALL_D), ("SGRP", _ALL_D),
    ("SD1", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SD2", _NUM_D + _EDIT_D + ["DG"]),
    ("SD3", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SC1", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SC2", _NUM_D + _EDIT_D + ["DG"]),
    ("SP1", _NUM_D + _EDIT_D + ["DG"]),
    ("SP2", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SE1", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SE2", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SE3", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SZ1", _ALNUM_D + ["DA", "DG"]),
    ("SG1", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SG2", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("SG3", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("L(2:4)", _ALL_D), ("SD1(2:3)", _ALL_D),
    ('"AB"', _ALNUM_D + ["DA", "DG"]), ('"12345678"', _ALL_D), ('"-12.345"', _ALNUM_D + ["DG"]), ("123", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("-4.56", _NUM_D + _EDIT_D), ("0", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]),
    ("1234567.891", _NUM_D + _EDIT_D),
    ("ZERO", _ALNUM_D + _NUM_D + _EDIT_D + ["DG"]), ("SPACE", _ALNUM_D + ["DA", "DG"]),
    ("HIGH-VALUE", _ALNUM_D + ["DA", "DG", "DD1", "DD2", "DD4"]),
    ("LOW-VALUE", _ALNUM_D + ["DA", "DG", "DD1", "DD2", "DD4"]),
    ("QUOTE", _ALNUM_D + ["DA", "DG", "DD1"]),
    ('ALL "AB"', _ALNUM_D + ["DA", "DG"]),
    ('ALL "7"', _ALNUM_D + ["DG", "DD1", "DD2", "DD3", "DE1", "DE3"]),
]


def move_program():
    proc = ["PERFORM 500 TIMES", "ACCEPT L", 'IF L = "END" STOP RUN END-IF',
            "MOVE L TO SX3 SGRP SD1 SD2 SD3 SC1 SC2 SP1 SP2 SZ1",
            "MOVE SD2 TO SE1 SE3 MOVE SD1 TO SE2"]
    for i, (src, dests) in enumerate(MOVE_SOURCES):
        proc.append("MOVE ALL \"#\" TO GD")
        proc.append("MOVE %s TO %s" % (src, " ".join(dests)))
        proc.append('DISPLAY "%d[" GD "]"' % i)
        if not src[0].isdigit() and src[0] not in '"-' and " " not in src and "(" not in src and \
                src not in ("ZERO", "SPACE", "HIGH-VALUE", "LOW-VALUE", "QUOTE"):
            proc.append('DISPLAY "%d<" %s ">"' % (i, src))
    proc += ["DISPLAY DD1 \"|\" DD2 \"|\" DD3 \"|\" DD4 \"|\" DC1 \"|\" DC2 \"|\" DC3 \"|\" DP1 \"|\" DP2",
             "INITIALIZE GD", 'DISPLAY "I[" GD "]"',
             "END-PERFORM", "STOP RUN."]
    return program(MOVE_DATA, "\n".join(proc))


_MOVE_LINES = ["123", "12345", "-12.5", "+7", "  42  ", "ABC", "12AB", "A1B2", "0", "000000000000",
               "999999999999", "1,234.56", "1.2.3", "-", "+", ".5", "5.", " -0.004", "12 34", "1234p",
               "123u", "\x00\x00\x00\x00", "12345678.123", "-99999.999", "00012", "7", "  ", "",
               "12}4567A", "{}pqrstuvwxy", "+123-456", "9999y999", "1 2 3 4 5 6", "-1", "0.005", "999.995"]


def move_stdin(seed, n):
    rng = random.Random(seed)
    lines = list(_MOVE_LINES)
    pool = "0123456789" * 3 + " .-+,ABCpqy}" + "\x00\xff\x81"
    for _ in range(n):
        k = rng.randrange(0, 13)
        if rng.random() < 0.5:
            s = "".join(rng.choice("0123456789") for _ in range(k))
            if rng.random() < 0.4 and s:
                i = rng.randrange(len(s) + 1)
                s = s[:i] + "." + s[i:]
            if rng.random() < 0.4:
                s = rng.choice("+-") + s
            if rng.random() < 0.3:
                s = " " * rng.randrange(3) + s
        else:
            s = "".join(rng.choice(pool) for _ in range(k))
        if s[:3] == "END":
            s = "X" + s
        lines.append(s[:12])
    return ("\n".join(lines) + "\nEND\n").encode("latin-1")


# ---------------------------------------------------------------- edited pictures

EDIT_PICS = [
    "ZZZ,ZZ9.99", "Z(7).ZZ", "ZZZZ", "9(5).99", "999", "-(6)9.99", "+(6)9.99", "-9(5).9", "+9(5)",
    "9(5)-", "9(5)+", "ZZ,ZZ9.99-", "ZZ,ZZ9.99+", "ZZ,ZZ9.99CR", "ZZ,ZZ9.99DB", "$$$,$$9.99", "$ZZ,ZZ9.99",
    "$**,**9.99", "**,***.**", "***,**9.99-", "$$$,$$9.99CR", "$(6).99", "-,---,--9", "+,+++.++", "--.--",
    "Z,ZZZ.ZZ", "99/99/99", "9B9B9", "ZZBZZ9", "Z0Z09", "999.999", "9(3)V99", "ZZ9V9", "+Z,ZZ9", "-ZZ9.9",
    "$--,--9.99", "$B$$9", "-B--9", "ZZZ.99", "Z(4).9(3)", "9", "Z", "--", "+9", "$9", "*9.9", "9.9", "9.99",
    "-(3).99", "$$.99", "$(3)", "+(3)", "*(3)", "**.**", "ZZ.ZZ",
    "99B99", "9(4)0", "Z/Z", "-9,999", "+Z(3),Z(3).99", "$Z(3),Z(3).99-", "9,999,999.9999",
]
EDIT_PICS_BWZ = ["ZZ9", "9(3).99", "-(3)9", "$$9.99", "9(4)", "+9(3)"]


def edit_program():
    data = ["01 IN-A PIC S9(7)V9(4) SIGN LEADING SEPARATE.", "01 S1 PIC S9(7)V9(3).", "01 S2 PIC 9(5)V99.",
            "01 S3 PIC S9(4) COMP.", "01 S4 PIC S9(3)V9(4) COMP-3.", "01 S5 PIC S9(9).", "01 S6 PIC SV9(3).",
            "01 R1 PIC S9(7)V9(4).", "01 R2 PIC 9(4)V9.", "01 R3 PIC S9(5)V99 COMP-3.", "01 WS-CNT PIC 9(4).", "01 GE."]
    n = 0
    for p in EDIT_PICS:
        data.append("  05 E%d PIC %s." % (n, p))
        n += 1
    for p in EDIT_PICS_BWZ:
        data.append("  05 E%d PIC %s BLANK WHEN ZERO." % (n, p))
        n += 1
    proc = ["ACCEPT WS-CNT", "PERFORM WS-CNT TIMES", "ACCEPT IN-A", "MOVE IN-A TO S1 S2 S3 S4 S5 S6"]
    for src in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        proc.append("MOVE %s TO %s" % (src, " ".join("E%d" % i for i in range(n))))
        proc.append('DISPLAY "%s[" GE "]"' % src)
    for i in range(n):
        proc.append("MOVE S1 TO E%d MOVE E%d TO R1 R2 R3" % (i, i))
        proc.append('DISPLAY "%d " R1 " " R2 " " R3' % i)
    proc.append("MOVE E0 TO E5 E12 E15 E26 E30")
    proc.append('DISPLAY "X[" GE "]"')
    proc += ["END-PERFORM", "STOP RUN."]
    return program("\n".join(data), "\n".join(proc))


def edit_stdin(seed, n):
    rng = random.Random(seed)
    vals = ["+0.0000", "-0.0000", "+1.0000", "-1.0000", "+0.0010", "-0.0010", "+0.0050", "-0.9990",
            "+9999999.9999", "-9999999.9999", "+1234567.8910", "-1234567.8910", "+100.0000", "-100.0000",
            "+10.0000", "+1000.0000", "-1000.0000", "+0.5000", "-0.0100", "+99.9900", "+12.3400", "-5.0000",
            "+105.0000", "+0.0500", "+1000000.0000", "-10000.0000", "+100000.0000"]
    for _ in range(n):
        mag = rng.choice([1, 10, 100, 1000, 10000, 100000, 1000000, 9999999])
        v = rng.uniform(-mag, mag)
        vals.append(("-" if v < 0 else "+") + "%.4f" % abs(round(v, rng.choice([0, 1, 2, 3, 4]))))
    return (("%04d\n" % len(vals)) + "\n".join(vals) + "\n").encode("ascii")


# ---------------------------------------------------------------- comparisons / conditions

CMP_DATA = """
01 L PIC X(12).
01 LR REDEFINES L.
  05 RN PIC 9(3).
    88 RN-SMALL VALUE 1 THRU 99, 500.
  05 RS PIC S9(3).
    88 RS-NEG VALUE -999 THRU -1.
  05 RX PIC X(3).
    88 RX-AM VALUE "AAA" THRU "MZZ", "ZZZ".
  05 RP PIC S9(3) COMP-3.
  05 RQ PIC S9 SIGN LEADING SEPARATE.
01 M PIC X(12).
01 MR REDEFINES M.
  05 MN PIC 9(3).
  05 MS PIC S9(3).
  05 MX PIC X(3).
  05 MP PIC S9(3) COMP-3.
  05 FILLER PIC X.
01 A5 PIC X(5).
01 B3 PIC X(3).
01 N1 PIC 9(3).
01 N2 PIC S9(3)V9.
01 C1 PIC S9(4) COMP.
01 P1 PIC S9(3)V99 COMP-3.
01 DS PIC S9(3) SIGN LEADING SEPARATE.
01 U2 PIC 9(4) COMP.
"""
CMP_PAIRS = [
    ("A5", "B3"), ("A5", '"AB"'), ("A5", "SPACES"), ("A5", "ZERO"), ("A5", "HIGH-VALUES"),
    ("A5", "LOW-VALUES"), ("A5", 'ALL "AB"'), ("L", "M"), ("RX", "MX"), ("B3", "A5"), ('"M"', "B3"),
    ("N1", "12"), ("N1", "N2"), ("N2", "1.5"), ("N2", "C1"), ("C1", "P1"), ("P1", "-3"), ("DS", "N1"),
    ("N1", "ZERO"), ("N2", "ZERO"), ("C1", "0"), ("DS", "-12"), ("U2", "C1"), ("12", "N1"),
    ("RN", "12"), ("RN", "MN"), ("RS", "-5"), ("RS", "MS"), ("RS", "0"), ("RN", "ZERO"), ("RS", "N2"),
    ("RN", "N2"), ("RP", "5"), ("RP", "MN"), ("RQ", "3"), ("RN", "C1"), ("C1", "RN"), ("RS", "P1"),
    ("N1", '"012"'), ("N1", "A5"), ("RN", "RX"), ("C1", '"0042"'), ("N1", "SPACES"), ("RN", "SPACES"),
    ("RN", "HIGH-VALUES"), ("RS", "SPACES"), ("RN", "LOW-VALUES"), ("A5", "12"), ("RX", "N1"),
    ("N1 + 1", "N2 * 2"), ("RN + 0", "12"), ("C1 / 3", "N2"), ("L(2:3)", "MX"), ("L(1:2)", '"12"'),
]
CMP_CONDS = [
    "L IS NUMERIC", "RN IS NUMERIC", "RS IS NUMERIC", "RP IS NUMERIC", "RQ IS NUMERIC", "RX IS NUMERIC",
    "L(1:3) IS NUMERIC", "A5 IS ALPHABETIC", "A5 IS ALPHABETIC-UPPER", "A5 IS ALPHABETIC-LOWER",
    "RX IS NOT ALPHABETIC", "N2 IS POSITIVE", "N2 IS NEGATIVE", "N2 IS ZERO", "RS IS POSITIVE",
    "C1 IS NEGATIVE", "P1 IS NOT ZERO", "RN-SMALL", "RS-NEG", "RX-AM", "NOT RX-AM",
    "RN = 1 OR 2 OR 12", "A5 = B3 AND N1 > 5 OR C1 < 0", "N1 NOT < 100 AND NOT > 500",
    "RN IS NUMERIC AND RN > 100", "C1 IS NUMERIC",
]


def cmp_program():
    proc = ["PERFORM 2000 TIMES", "ACCEPT L", 'IF L = "END" STOP RUN END-IF', "ACCEPT M",
            "MOVE L TO A5 N1 N2 C1 P1 DS U2", "MOVE M TO B3"]
    for a, b in CMP_PAIRS:
        for op in ("=", "<", ">"):
            proc.append('IF %s %s %s DISPLAY "T" WITH NO ADVANCING ELSE DISPLAY "F" WITH NO ADVANCING END-IF'
                        % (a, op, b))
        proc.append('DISPLAY " " WITH NO ADVANCING')
    for c in CMP_CONDS:
        proc.append('IF %s DISPLAY "T" WITH NO ADVANCING ELSE DISPLAY "F" WITH NO ADVANCING END-IF' % c)
    proc += [
        "EVALUATE TRUE ALSO N1",
        '  WHEN RX-AM ALSO 0 THRU 50 DISPLAY " E1" WITH NO ADVANCING',
        '  WHEN N2 > 5 ALSO ANY DISPLAY " E2" WITH NO ADVANCING',
        '  WHEN OTHER DISPLAY " E3" WITH NO ADVANCING',
        "END-EVALUATE",
        "EVALUATE RX ALSO C1 > 10",
        '  WHEN "AAA" THRU "CCC" ALSO TRUE',
        '  WHEN "123" ALSO FALSE DISPLAY " F1" WITH NO ADVANCING',
        '  WHEN NOT SPACES ALSO ANY DISPLAY " F2" WITH NO ADVANCING',
        '  WHEN OTHER DISPLAY " F3" WITH NO ADVANCING',
        "END-EVALUATE",
        'DISPLAY " " RN "|" RS "|" RQ "|" L',
        "END-PERFORM", "STOP RUN."]
    return program(CMP_DATA, "\n".join(proc))


def cmp_stdin(seed, n):
    rng = random.Random(seed)
    fixed = ["123", "012", "12", "-12.5", "ABC", "abc", "AB", "", "000000000000", "0120120120+3",
             "999-99ZZZ", "12 12 AAA", " 12 12MZZ", "00100pAbC\x00\x5d-4", "0050050\x00\x00\x00\x12\x3c+0",
             "\xff\xff\xff\xff\xff\xff", "\x00\x00\x00\x00\x00\x00\x00\x00", "5", "500", "42", "0042", "1.5", "3"]
    pool = "0123456789" * 4 + "   ABMZabz-+.pqy}\x00\xff"
    lines = []
    for i in range(n):
        for _ in range(2):
            r = rng.random()
            if r < 0.3:
                s = rng.choice(fixed)
            elif r < 0.6:
                s = "".join(rng.choice("0123456789") for _ in range(rng.randrange(1, 13)))
            else:
                s = "".join(rng.choice(pool) for _ in range(rng.randrange(0, 13)))
            if s[:3] == "END":
                s = "X" + s
            lines.append(s)
    return ("\n".join(lines) + "\nEND\n").encode("latin-1")


# ---------------------------------------------------------------- STRING / UNSTRING / INSPECT / functions

STR_DATA = """
01 L PIC X(20).
01 M PIC X(20).
01 T PIC X(16).
01 P PIC 99.
01 PX REDEFINES P PIC XX.
01 C1 PIC 9(3).
01 C2 PIC 9(3).
01 C3 PIC S9(2) COMP.
01 U1 PIC X(5).
01 U2 PIC X(5) JUSTIFIED RIGHT.
01 U3 PIC 9(4).
01 U4 PIC S9(3)V9.
01 D1 PIC XX.
01 D2 PIC X.
01 K1 PIC 99.
01 K2 PIC 9.
01 TAL PIC 99.
01 N PIC S9(5)V99.
01 R PIC S9(7)V9(3).
01 NS PIC S9(3).
"""
STR_PROC = """
PERFORM 2000 TIMES
ACCEPT L
IF L = "END" STOP RUN END-IF
ACCEPT M
ACCEPT PX
IF PX IS NOT NUMERIC MOVE 1 TO P END-IF
MOVE ALL "." TO T
STRING L DELIMITED BY SPACE "-" DELIMITED BY SIZE M DELIMITED BY "," INTO T WITH POINTER P ON OVERFLOW DISPLAY "OV" WITH NO ADVANCING NOT ON OVERFLOW DISPLAY "NO" WITH NO ADVANCING END-STRING
DISPLAY "[" T "]" P
MOVE ALL "." TO T
STRING L(1:3) M(2:4) DELIMITED BY "  " "END" SPACE ZERO DELIMITED BY SIZE INTO T
DISPLAY "[" T "]"
MOVE ALL "#" TO U1 U2 D1 D2 MOVE 0 TO U3 U4 K1 K2 TAL
UNSTRING L DELIMITED BY "," OR ALL SPACE INTO U1 DELIMITER IN D1 COUNT IN K1 U2 U3 DELIMITER IN D2 U4 COUNT IN K2 WITH POINTER P TALLYING IN TAL ON OVERFLOW DISPLAY "OV" WITH NO ADVANCING NOT ON OVERFLOW DISPLAY "NO" WITH NO ADVANCING END-UNSTRING
DISPLAY "[" U1 "|" U2 "|" U3 "|" U4 "|" D1 "|" D2 "|" K1 "|" K2 "|" TAL "|" P "]"
MOVE ALL "#" TO U1 U2
UNSTRING M INTO U1 U2 U3
DISPLAY "[" U1 "|" U2 "|" U3 "]"
UNSTRING M DELIMITED BY ALL "ab" OR "1" INTO U1 U2 U3 U1
DISPLAY "[" U1 "|" U2 "|" U3 "]"
MOVE 0 TO C1 C2 C3
INSPECT L TALLYING C1 FOR ALL "A" C2 FOR LEADING SPACE C3 FOR CHARACTERS BEFORE INITIAL ","
DISPLAY C1 " " C2 " " C3
MOVE 0 TO C1 C2 C3
INSPECT L TALLYING C1 FOR ALL "AB" "B" AFTER INITIAL "A" C2 FOR TRAILING SPACE C3 FOR ALL ZERO
DISPLAY C1 " " C2 " " C3
MOVE M TO T
INSPECT T REPLACING ALL "A" BY "Z" LEADING "0" BY SPACE FIRST "," BY ";" ALL "ab" BY "XY"
DISPLAY "[" T "]"
MOVE M TO T
INSPECT T REPLACING CHARACTERS BY "*" AFTER INITIAL ","
DISPLAY "[" T "]"
MOVE M TO T
INSPECT T REPLACING CHARACTERS BY "*" BEFORE INITIAL "." ALL "*" BY "+" AFTER "**"
DISPLAY "[" T "]"
MOVE M TO T
INSPECT T REPLACING ALL SPACES BY ZEROS TRAILING "0" BY "."
DISPLAY "[" T "]"
MOVE M TO T
INSPECT T CONVERTING "abc1" TO "XYZ9" AFTER INITIAL ","
DISPLAY "[" T "]"
MOVE L TO T
INSPECT T CONVERTING "ABCDEFGHIJKLMNOPQRSTUVWXYZ" TO "abcdefghijklmnopqrstuvwxyz"
INSPECT T(3:5) REPLACING ALL "a" BY "@"
DISPLAY "[" T "]"
MOVE L TO NS
MOVE 0 TO C1
INSPECT NS TALLYING C1 FOR ALL "1" REPLACING ALL "1" BY "7"
DISPLAY NS " " C1
DISPLAY "[" FUNCTION UPPER-CASE(L) "][" FUNCTION LOWER-CASE(M) "]"
DISPLAY "[" FUNCTION REVERSE(L) "][" FUNCTION TRIM(M) "][" FUNCTION TRIM(L LEADING) "][" FUNCTION TRIM(L TRAILING) "]"
MOVE FUNCTION UPPER-CASE(L(1:4)) TO U1 MOVE FUNCTION TRIM(M) TO U2 DISPLAY "[" U1 "|" U2 "]"
MOVE L TO N MOVE M TO U3
COMPUTE R = FUNCTION LENGTH(L) + FUNCTION LENGTH(FUNCTION TRIM(M)) + FUNCTION LENGTH(U3) DISPLAY R
COMPUTE R = FUNCTION INTEGER(N) + FUNCTION INTEGER-PART(N) * 1000 DISPLAY R
COMPUTE R = FUNCTION ABS(N) + FUNCTION MAX(N, U3, 5) - FUNCTION MIN(N, U3, 2.5) DISPLAY R
IF U3 NOT = 0
COMPUTE R = FUNCTION MOD(N, U3) + 1000 * FUNCTION REM(N, U3) DISPLAY R
END-IF
IF FUNCTION MOD(U3, 7) = 3 DISPLAY "M3" END-IF
END-PERFORM
STOP RUN.
"""


def str_program():
    return program(STR_DATA, STR_PROC)


def str_stdin(seed, n):
    rng = random.Random(seed)
    words = ["A", "AB", "ABAB", "abc", "ab", "1", "12", "-12.5", "007", "", " ", "  ", ",", ",,", ".", "0", "000",
             "HELLO", "a,b", "X Y", "END", "1234567", "B", "AAB", "ba", "3.75", "-4.5", "99999.99"]
    lines = []
    for _ in range(n):
        for _k in range(2):
            s = "".join(rng.choice(words) + rng.choice(["", " ", ",", "  ", ""]) for _ in range(rng.randrange(0, 6)))
            if s[:3] == "END":
                s = " " + s
            lines.append(s[:rng.choice([20, 20, 25, 12])])
        lines.append(rng.choice(["01", "01", "01", "05", "12", "16", "17", "20", "21", "00", "99", "  ", "A"]))
    return ("\n".join(lines) + "\nEND\n").encode("latin-1")


# ---------------------------------------------------------------- control flow

FLOW_DATA = """
01 I PIC 99.
01 J PIC 99.
01 K PIC S9(3) VALUE 0.
01 N PIC 9(2).
01 T.
  05 TE OCCURS 4 INDEXED BY TX.
    10 TV PIC 9(2) OCCURS 3 INDEXED BY TY.
01 W PIC X(3).
"""
FLOW_PROC = """
@MAIN-PARA.
ACCEPT N
DISPLAY "N=" N
PERFORM P1
PERFORM P1 THRU P3
PERFORM S2
PERFORM P4 N TIMES
PERFORM P5 VARYING I FROM 1 BY 1 UNTIL I > 3 AFTER J FROM 3 BY -1 UNTIL J < 2
DISPLAY "IJ " I " " J
PERFORM VARYING I FROM 1 BY 2 UNTIL I > N
  IF I = 3 EXIT PERFORM CYCLE END-IF
  IF I > 6 EXIT PERFORM END-IF
  DISPLAY "V" I
END-PERFORM
DISPLAY "I " I
PERFORM WITH TEST AFTER VARYING I FROM 5 BY 1 UNTIL I >= N
  DISPLAY "TA" I
END-PERFORM
PERFORM WITH TEST AFTER UNTIL K > 3 ADD 2 TO K DISPLAY "K" K END-PERFORM
PERFORM UNTIL K < 0 SUBTRACT 3 FROM K END-PERFORM DISPLAY "K" K
PERFORM VARYING TX FROM 1 BY 1 UNTIL TX > 4 AFTER TY FROM 1 BY 1 UNTIL TY > 3
  COMPUTE TV(TX, TY) = TX * 10 + TY
END-PERFORM
DISPLAY T
SET TX TO 2 SET TY TO 3 DISPLAY TV(TX, TY) " " TV(TX + 1, TY - 2) " " TE(4)
SET TX UP BY 2 SET TY DOWN BY 1 DISPLAY TV(TX, TY) SET I TO TX DISPLAY I
MOVE N TO I
IF N > 5 NEXT SENTENCE ELSE DISPLAY "LE5" END-IF
DISPLAY "SAME SENTENCE".
DISPLAY "NEXT SENTENCE".
PERFORM P6 THRU P6-EXIT
PERFORM P8
PERFORM
  DISPLAY "ONCE"
  IF N = 7 EXIT PERFORM END-IF
  DISPLAY "ONCE2"
END-PERFORM
PERFORM P10 THRU P11
IF N = 9 PERFORM P12.
DISPLAY "FALLING INTO P1".
@P1.
DISPLAY "P1".
@P2.
DISPLAY "P2"
IF N = 3 GO TO P3.
DISPLAY "P2B".
@P3.
DISPLAY "P3".
@S2 SECTION.
@S2A.
DISPLAY "S2A"
IF N = 4 EXIT SECTION.
IF N = 5 GO TO S2C.
DISPLAY "S2A-END".
@S2B.
DISPLAY "S2B"
IF N = 6 EXIT PARAGRAPH.
DISPLAY "S2B-END".
@S2C.
DISPLAY "S2C".
@S3 SECTION.
@P4.
ADD 1 TO K DISPLAY "P4 " K.
@P5.
DISPLAY "P5 " I J.
@P6.
DISPLAY "P6"
IF N = 2 GO TO P6-EXIT.
IF N = 8 GO TO P7.
DISPLAY "P6B".
@P6-EXIT.
EXIT.
@P7.
DISPLAY "P7 (REACHED BY FALL THROUGH OR GO TO OUT OF THE RANGE)".
@P8.
DISPLAY "P8"
PERFORM P9
DISPLAY "P8B".
@P9.
DISPLAY "P9"
IF N = 1 MOVE 3 TO RETURN-CODE STOP RUN.
@P10.
DISPLAY "P10"
IF N = 10 GO TO P1.
@P11.
DISPLAY "P11".
@P12.
DISPLAY "P12"
MOVE 200 TO RETURN-CODE
IF N = 9 GOBACK.
@P13.
DISPLAY "P13 END OF PROGRAM"
MOVE 300 TO K
MOVE K TO RETURN-CODE.
"""


def flow_program():
    return program(FLOW_DATA, FLOW_PROC)


# ---------------------------------------------------------------- files / ACCEPT

FILE_ENV = """
SELECT FA ASSIGN TO "A.DAT" ORGANIZATION IS LINE SEQUENTIAL FILE STATUS IS ST.
SELECT FB ASSIGN TO "B.DAT" ORGANIZATION IS LINE SEQUENTIAL FILE STATUS IS ST.
SELECT FC ASSIGN TO "C.DAT" ORGANIZATION IS LINE SEQUENTIAL FILE STATUS IS ST.
SELECT FN ASSIGN TO "NOPE.DAT" ORGANIZATION IS LINE SEQUENTIAL FILE STATUS IS ST.
"""
FILE_DATA = """
FILE SECTION.
FD FA.
01 RA PIC X(6).
FD FB.
01 RB.
  05 RB1 PIC X(4).
  05 RB2 PIC 9(2).
01 RB-LONG PIC X(10).
FD FC.
01 RC PIC X(5).
FD FN.
01 RN PIC X(5).
WORKING-STORAGE SECTION.
01 ST PIC XX.
01 W PIC X(8) VALUE "########".
01 N PIC 9(4).
01 G.
  05 G1 PIC X(3) VALUE "abc".
  05 G2 PIC S9(3) COMP-3 VALUE -12.
"""
FILE_PROC = """
DISPLAY "[" RA "][" RB "][" RB-LONG "]"
READ FA AT END DISPLAY "AE" END-READ DISPLAY "R-UNOPEN " ST
WRITE RB DISPLAY "W-UNOPEN " ST
CLOSE FA DISPLAY "C-UNOPEN " ST
OPEN INPUT FN DISPLAY "O-MISSING " ST
READ FN AT END DISPLAY "AE" END-READ DISPLAY "R-MISSING " ST
CLOSE FN DISPLAY "C-MISSING " ST
OPEN EXTEND FN DISPLAY "O-EXT-MISSING " ST
OPEN INPUT FA DISPLAY "OPEN " ST
OPEN INPUT FA DISPLAY "OPEN2 " ST
PERFORM 12 TIMES
  READ FA INTO W AT END DISPLAY "AE [" RA "] " ST
    NOT AT END DISPLAY "[" RA "][" W "] " ST
  END-READ
  DISPLAY "ST " ST
END-PERFORM
READ FA DISPLAY "NOCLAUSE " ST
WRITE RA DISPLAY "W-ON-INPUT " ST
CLOSE FA DISPLAY "CLOSE " ST
CLOSE FA DISPLAY "CLOSE2 " ST
OPEN OUTPUT FB DISPLAY "OO " ST
MOVE "AB" TO RB1 MOVE 7 TO RB2 WRITE RB DISPLAY "W " ST
MOVE SPACES TO RB WRITE RB
MOVE "0123456789" TO RB-LONG WRITE RB-LONG
WRITE RB FROM "XY" DISPLAY "[" RB-LONG "]"
MOVE " A" TO RB WRITE RB
MOVE "Q" TO RB WRITE RB-LONG
WRITE RB FROM G
READ FB AT END DISPLAY "AE" END-READ DISPLAY "R-ON-OUT " ST
MOVE 5 TO N WRITE RB FROM N
CLOSE FB
OPEN EXTEND FB MOVE "EXT" TO RB WRITE RB CLOSE FB
OPEN INPUT FB READ FB INTO N DISPLAY N READ FB INTO G DISPLAY G
CLOSE FB OPEN INPUT FB READ FB DISPLAY RB CLOSE FB
OPEN OUTPUT FC
OPEN INPUT FA READ FA DISPLAY RA
STOP RUN.
"""


def file_program():
    return program(FILE_DATA, FILE_PROC, env=FILE_ENV)


NOSTATUS_ENV = """
SELECT FN ASSIGN TO "NOPE2.DAT" ORGANIZATION IS LINE SEQUENTIAL.
SELECT FA ASSIGN TO "A.DAT" ORGANIZATION IS LINE SEQUENTIAL.
SELECT FO ASSIGN TO "O.DAT" ORGANIZATION IS LINE SEQUENTIAL.
"""
NOSTATUS_DATA = """
FILE SECTION.
FD FA.
01 RA PIC X(6).
FD FN.
01 RN PIC X(5).
FD FO.
01 RO PIC X(5).
WORKING-STORAGE SECTION.
01 I PIC 99 VALUE 0.
"""
NOSTATUS_PROC = """
DISPLAY "START"
ACCEPT I
OPEN OUTPUT FO MOVE "HELLO" TO RO WRITE RO
IF I = 1 OPEN INPUT FN.
IF I = 2 READ FA AT END DISPLAY "AE" END-READ.
IF I = 3 CLOSE FA.
IF I = 4 WRITE RN.
IF I = 8 OPEN EXTEND FN.
OPEN INPUT FA
IF I = 5 OPEN INPUT FA.
PERFORM 3 TIMES READ FA AT END DISPLAY "AE" NOT AT END DISPLAY RA END-READ END-PERFORM
IF I = 6 READ FA AT END DISPLAY "AE2" END-READ.
IF I = 7 PERFORM 9 TIMES READ FA DISPLAY RA END-PERFORM.
IF I = 9 ACCEPT RA DISPLAY "ACC" RA.
DISPLAY "DONE" WITH NO ADVANCING
STOP RUN.
"""


def nostatus_program():
    return program(NOSTATUS_DATA, NOSTATUS_PROC, env=NOSTATUS_ENV)


ACCEPT_DATA = """
01 A PIC X(5).
01 N PIC S9(3)V99.
01 M PIC 9(3).
01 C PIC S9(4) COMP.
01 P PIC 9(3)V9 COMP-3.
01 E PIC ZZ9.9.
01 G.
  05 G1 PIC XX.
  05 G2 PIC 99.
01 BIG PIC X(9000).
01 CNT PIC 9(5).
"""
ACCEPT_PROC = """
MOVE "ABCDE" TO A
PERFORM 4 TIMES
ACCEPT A DISPLAY "[" A "]"
ACCEPT N DISPLAY "[" N "]"
ACCEPT M DISPLAY "[" M "]"
ACCEPT C DISPLAY "[" C "]"
ACCEPT P DISPLAY "[" P "]"
ACCEPT G DISPLAY "[" G "]"
ACCEPT E DISPLAY "[" E "]"
END-PERFORM
ACCEPT BIG
MOVE 0 TO CNT INSPECT BIG TALLYING CNT FOR ALL "x" DISPLAY CNT
ACCEPT BIG
MOVE 0 TO CNT INSPECT BIG TALLYING CNT FOR ALL "x" DISPLAY CNT
ACCEPT A DISPLAY "[" A "]"
ACCEPT A DISPLAY "[" A "]"
ACCEPT A DISPLAY "[" A "]"
STOP RUN.
"""


def accept_program():
    return program(ACCEPT_DATA, ACCEPT_PROC)
