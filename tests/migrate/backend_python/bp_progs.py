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
            "01 WS-CNT PIC 9(4).", "01 GOP."]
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
            return "(%s ** %s)" % (expr(depth - 1), rng.choice(["2", "3", "0", "-1", "-2", "1"]))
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
