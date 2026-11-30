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
    "$--,--9.99", "$B$$9", "-B--9", "ZZZ.99", "Z(4).9(3)", "9", "Z", "-", "+9", "$9", "*9.9", "9.9", ".99",
    "-(3).99", "$$.99", "$(3)", "+(3)", "*(3)", "**.**", "ZZ.ZZ",
    "99B99", "9(4)0", "Z/Z", "-9,999", "+Z(3),Z(3).99", "$Z(3),Z(3).99-", "9,999,999.9999",
]
EDIT_PICS_BWZ = ["ZZ9", "9(3).99", "-(3)9", "$$9.99", "**9", "+9(3)"]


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
