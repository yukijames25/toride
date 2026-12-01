"""Generators of COBOL probe programs for the oracle property tests.

Every case is one paragraph; cases that cobc itself rejects are dropped
(see build_cases) so the oracle decides what is legal COBOL.
"""
from __future__ import annotations

import random
import re
import subprocess
import os

NUM = [
    ("UD1", "9(3)"), ("UD2", "9(5)V99"), ("UD3", "V9(4)"), ("SD1", "S9(4)"), ("SD2", "S9(3)V9(3)"),
    ("SLS", "S9(5)V99 SIGN LEADING SEPARATE"), ("STS", "S9(3) SIGN TRAILING SEPARATE"),
    ("SLO", "S9(4) SIGN LEADING"), ("B1", "9(2) COMP"), ("B2", "S9(4) COMP"), ("B3", "S9(7)V99 COMP"),
    ("B4", "9(12) COMP"), ("P1", "9(3) COMP-3"), ("P2", "S9(5)V99 COMP-3"), ("P3", "S9(4) COMP-3"),
    ("P4", "S9(9)V9(9) COMP-3"), ("UD4", "9(9)"), ("SD3", "S9(16)V99"),
]
ALN = [("X1", "X(5)"), ("X2", "X(12)"), ("XJ", "X(8) JUSTIFIED RIGHT"), ("A1", "A(4)"), ("X3", "X")]
EDT = [
    ("E1", "ZZ,ZZ9.99"), ("E2", "-(5)9.99"), ("E3", "$$$,$$9.99CR"), ("E4", "+9(4)"), ("E5", "***,**9.99-"),
    ("E6", "9(3).99DB"), ("E7", "ZZZ9 BLANK WHEN ZERO"), ("E8", "99/99/99"), ("E9", "XXBXX"), ("E10", "ZZZ.ZZ"),
    ("E11", "+++,++9.9"), ("E12", "$9(4).99"), ("E13", "-9(3)"), ("E14", "9(4)-"), ("E15", "$ZZ,ZZ9.99+"),
    ("E16", "Z(3)9B99"), ("E17", "**,***.**"), ("E18", "----"), ("E19", "$$$$"), ("E20", "0099.9"),
]
GRP = [("G1", None)]
NUMERIC_NAMES = [n for n, _ in NUM]


def header(name):
    L = ["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. %s." % name, "       DATA DIVISION.",
         "       WORKING-STORAGE SECTION."]
    for n, pic in NUM + ALN + EDT:
        L.append("       01  %s PIC %s." % (n, pic))
    L += ["       01  G1.", "           05 G1A PIC X(3).", "           05 G1N PIC 9(3).",
          "           05 G1P PIC S9(3) COMP-3.",
          "       01  T1 PIC X(20).", "       01  T2 PIC X(20).", "       01  T3 PIC X(6).",
          "       01  CNT PIC 9(3).", "       01  PTR PIC 99.", "       01  TL PIC 99.",
          "       PROCEDURE DIVISION."]
    return L


def numlit(rng, maxint=6, maxdec=4, signed=True):
    i = rng.choice([0, 0, 1, 2, 3, maxint, rng.randint(0, maxint)])
    d = rng.choice([0, 0, 0, 1, 2, maxdec])
    ip = "".join(rng.choice("0123456789") for _ in range(i)) or "0"
    if rng.random() < 0.15:
        ip = "9" * max(1, i)
    s = ip
    if d:
        s += "." + "".join(rng.choice("0123456789") for _ in range(d))
    if signed and rng.random() < 0.35:
        s = "-" + s
    return s


def strlit(rng):
    pool = ["ABC", "12345", " 12 ", "-12.5", "+7", "1,234.50", "HELLO WORLD", "", "  ", "12A", "007", "9" * 14,
            "abc", "A B", "1.2.3", "X", "0", "3.14159"]
    s = rng.choice(pool)
    return '"%s"' % (s if s else " ")


def stmt_lines(text):
    """Split a statement (words) into area-B lines no longer than 60 chars."""
    out, cur = [], ""
    for w in text.split(" "):
        if cur and len(cur) + 1 + len(w) > 58:
            out.append("           " + cur)
            cur = w
        else:
            cur = (cur + " " + w) if cur else w
    if cur:
        out.append("           " + cur)
    return out


def arith_cases(rng, n):
    cases = []
    names = NUMERIC_NAMES
    for _ in range(n):
        a, b, c, t = (rng.choice(names) for _ in range(4))
        t2 = rng.choice(names)
        pre = ["MOVE %s TO %s" % (numlit(rng), x) for x in {a, b, c, t, t2}]
        rd = " ROUNDED" if rng.random() < 0.4 else ""
        lit = numlit(rng)
        lit2 = numlit(rng, 3, 2)
        form = rng.randint(0, 17)
        if form == 0:
            s = "ADD %s TO %s%s" % (a, t, rd); verb = "ADD"
        elif form == 1:
            s = "ADD %s %s %s TO %s%s %s" % (a, lit, b, t, rd, t2); verb = "ADD"
        elif form == 2:
            s = "ADD %s %s GIVING %s%s" % (a, b, t, rd); verb = "ADD"
        elif form == 3:
            s = "SUBTRACT %s FROM %s%s" % (a, t, rd); verb = "SUBTRACT"
        elif form == 4:
            s = "SUBTRACT %s %s FROM %s GIVING %s%s" % (a, lit, b, t, rd); verb = "SUBTRACT"
        elif form == 5:
            s = "MULTIPLY %s BY %s%s" % (a, t, rd); verb = "MULTIPLY"
        elif form == 6:
            s = "MULTIPLY %s BY %s GIVING %s%s" % (a, b, t, rd); verb = "MULTIPLY"
        elif form == 7:
            s = "DIVIDE %s INTO %s%s" % (a, t, rd); verb = "DIVIDE"
        elif form == 8:
            s = "DIVIDE %s BY %s GIVING %s%s" % (a, b, t, rd); verb = "DIVIDE"
        elif form == 9:
            s = "DIVIDE %s BY %s GIVING %s%s REMAINDER %s" % (a, b, t, rd, t2); verb = "DIVIDE"
        elif form == 10:
            s = "DIVIDE %s INTO %s GIVING %s%s" % (a, b, t, rd); verb = "DIVIDE"
        elif form == 11:
            s = "COMPUTE %s%s = %s + %s * %s" % (t, rd, a, b, c); verb = "COMPUTE"
        elif form == 12:
            s = "COMPUTE %s%s = ( %s - %s ) / %s" % (t, rd, a, lit, b); verb = "COMPUTE"
        elif form == 13:
            s = "COMPUTE %s%s = %s / %s * %s" % (t, rd, a, b, lit2); verb = "COMPUTE"
        elif form == 14:
            s = "COMPUTE %s%s = %s ** %d - %s" % (t, rd, a, rng.choice([0, 1, 2, 3]), b); verb = "COMPUTE"
        elif form == 15:
            s = "COMPUTE %s%s %s = - %s / 3 + %s" % (t, rd, t2, a, lit); verb = "COMPUTE"
        elif form == 16:
            s = "SUBTRACT %s FROM %s%s" % (lit, t, rd); verb = "SUBTRACT"
        else:
            s = "ADD %s TO %s%s" % (lit, t, rd); verb = "ADD"
        if rng.random() < 0.45:
            s += ' ON SIZE ERROR DISPLAY "SE" NOT ON SIZE ERROR DISPLAY "OK" END-%s' % verb
        body = pre + [s, 'DISPLAY %s "|" %s' % (t, t2)]
        cases.append(body)
    return cases


def move_cases(rng, n):
    allf = NUM + ALN + EDT
    cases = []
    for _ in range(n):
        dst = rng.choice(allf + [("G1", None)])[0]
        k = rng.randint(0, 9)
        pre = []
        if k <= 4:
            src, pic = rng.choice(allf + [("G1", None)])
            if src in NUMERIC_NAMES or (src.startswith("E") and src != "E9"):
                pre.append("MOVE %s TO %s" % (numlit(rng), src))
            elif src == "G1":
                pre.append("MOVE %s TO G1A" % rng.choice(['"AB"', '"12"', '"x"']))
                pre.append("MOVE %s TO G1N" % numlit(rng, 3, 0, False))
                pre.append("MOVE %s TO G1P" % numlit(rng, 3, 0))
            else:
                pre.append("MOVE %s TO %s" % (strlit(rng), src))
        elif k <= 6:
            src = numlit(rng)
        elif k == 7:
            src = strlit(rng)
        else:
            src = rng.choice(["ZERO", "SPACE", "HIGH-VALUE", "LOW-VALUE", "QUOTE", 'ALL "AB"', 'ALL "7"', "ZEROS"])
        binpk = {n for n, pic in NUM if "COMP" in pic} | {"G1P"}
        if src.startswith('"') and dst in binpk and not src.strip('"').isdigit():
            continue        # translator refuses these (UnsupportedFeature); see docs/BACKEND_JAVA.md
        body = pre + ["MOVE %s TO %s" % (src, dst), 'DISPLAY "[" %s "]"' % dst]
        cases.append(body)
    return cases


def _out_of_range(name, lit):
    pic = dict(NUM)[name]
    if "COMP" in pic:
        return False
    m = re.match(r"(S?)(?:9\((\d+)\))?(?:V9+|V9\((\d+)\))?", pic.split(" ")[0])
    signed = pic.startswith("S")
    body = pic.split(" ")[0].lstrip("S")
    ip, _, fp = body.partition("V")

    def cnt(x):
        mm = re.match(r"9\((\d+)\)$", x)
        return int(mm.group(1)) if mm else x.count("9")
    t = lit.lstrip("+-")
    li, _, lf = t.partition(".")
    li, lf = li.lstrip("0"), lf.rstrip("0")
    if not (li or lf):
        return False
    return (lit.startswith("-") and not signed) or len(li) > cnt(ip) or len(lf) > cnt(fp)


def cmp_cases(rng, n):
    allf = NUM + ALN
    ops = ["=", "<", ">", "<=", ">=", "NOT ="]
    cases = []
    for _ in range(n):
        a = rng.choice(allf)[0]
        pre = []

        def setf(x):
            if x in NUMERIC_NAMES:
                pre.append("MOVE %s TO %s" % (numlit(rng, 3, 2), x))
            else:
                pre.append("MOVE %s TO %s" % (strlit(rng), x))
        setf(a)
        k = rng.randint(0, 9)
        if k <= 4:
            b = rng.choice(allf)[0]
            setf(b)
        elif k <= 6:
            b = numlit(rng, 3, 2)
        elif k == 7:
            b = strlit(rng)
        else:
            b = rng.choice(["ZERO", "SPACES", "HIGH-VALUES", "LOW-VALUES", 'ALL "1"'])
        kind = rng.randint(0, 9)
        if kind <= 6 and a not in NUMERIC_NAMES and k in (5, 6) and not b.isdigit():
            continue        # translator refuses these (UnsupportedFeature); see docs/BACKEND_JAVA.md
        if kind <= 6 and a in NUMERIC_NAMES and k in (5, 6) and _out_of_range(a, b):
            continue        # cobc folds these at compile time; translator refuses them
        if kind <= 6:
            cond = "%s %s %s" % (a, rng.choice(ops), b)
        elif kind == 7:
            cond = "%s IS %s" % (a, rng.choice(["NUMERIC", "NOT NUMERIC", "ALPHABETIC", "ALPHABETIC-UPPER"]))
        elif kind == 8:
            cond = "%s IS %s" % (rng.choice(NUMERIC_NAMES), rng.choice(["POSITIVE", "NEGATIVE", "ZERO", "NOT ZERO"]))
        else:
            cond = "%s + 1 %s %s * 2" % (rng.choice(NUMERIC_NAMES), rng.choice(ops), rng.choice(NUMERIC_NAMES))
        body = pre + ['IF %s DISPLAY "T" ELSE DISPLAY "F" END-IF' % cond]
        cases.append(body)
    return cases


def string_cases(rng, n):
    cases = []
    words = ["A,B,,C", "ONE TWO  THREE", "X;Y;Z", "  LEAD", "NODELIM", "AAAB", "A--B---C", "12,34", ""]
    for _ in range(n):
        w1, w2 = rng.choice(words), rng.choice(words)
        pre = ['MOVE "%s" TO T1' % (w1 or " "), 'MOVE "%s" TO T2' % (w2 or " "), "MOVE SPACES TO T3 X1 X2 XJ",
               "MOVE 0 TO CNT TL UD1", "MOVE %d TO PTR" % rng.choice([1, 1, 1, 2, 5, 0, 21, 30])]
        k = rng.randint(0, 9)
        if k == 0:
            s = ['STRING T1 DELIMITED BY SPACE "-" DELIMITED BY SIZE T2 DELIMITED BY "," INTO X2 WITH POINTER PTR'
                 ' ON OVERFLOW DISPLAY "OV" NOT ON OVERFLOW DISPLAY "NO" END-STRING']
        elif k == 1:
            s = ['STRING T1 T2 DELIMITED BY "  " INTO T3 ON OVERFLOW DISPLAY "OV" END-STRING']
        elif k == 2:
            s = ['STRING UD1 "/" T1 DELIMITED BY SIZE INTO X2']
        elif k == 3:
            s = ['UNSTRING T1 DELIMITED BY "," OR ";" INTO X1 X2 XJ TALLYING IN TL'
                 ' ON OVERFLOW DISPLAY "OV" NOT ON OVERFLOW DISPLAY "NO" END-UNSTRING']
        elif k == 4:
            s = ['UNSTRING T1 DELIMITED BY ALL SPACE INTO X1 DELIMITER IN T3 COUNT IN CNT X2 WITH POINTER PTR'
                 ' ON OVERFLOW DISPLAY "OV" END-UNSTRING']
        elif k == 5:
            s = ['UNSTRING T1 DELIMITED BY ALL "-" OR "," INTO X1 UD1 XJ']
        elif k == 6:
            s = ['INSPECT T1 TALLYING CNT FOR ALL "A" TL FOR LEADING SPACE UD1 FOR CHARACTERS BEFORE INITIAL ","']
        elif k == 7:
            s = ['INSPECT T1 REPLACING ALL "A" BY "Z" LEADING SPACE BY "*" FIRST "," BY ";" AFTER INITIAL "B"']
        elif k == 8:
            s = ['INSPECT T1 CONVERTING "ABC," TO "abc." AFTER INITIAL "X" BEFORE INITIAL "Z"',
                 'INSPECT T2 REPLACING CHARACTERS BY "#" BEFORE INITIAL " "']
        else:
            s = ['INSPECT T1 TALLYING CNT FOR ALL "--" ALL "A" AFTER INITIAL "," REPLACING ALL "--" BY "++"',
                 'INSPECT T2 TALLYING TL FOR CHARACTERS AFTER INITIAL " "']
        body = pre + s + ['DISPLAY "[" T1 "][" T2 "][" T3 "][" X1 "][" X2 "][" XJ "]" CNT " " TL " " PTR " " UD1']
        cases.append(body)
    return cases


def render(name, cases):
    """Returns (source_text, line -> case index map)."""
    L = header(name)
    where = {}
    for i, body in enumerate(cases):
        L.append("       C%04d." % i)
        where[len(L)] = i
        L.append('           DISPLAY "#%d".' % i)
        for st in body:
            lines = stmt_lines(st)
            lines[-1] += "."
            for ln in lines:
                L.append(ln)
                where[len(L)] = i
    L.append("       C-END.")
    L.append("           STOP RUN.")
    return "\n".join(L) + "\n", where


def build_cases(name, cases, workdir):
    """Drop the cases cobc rejects; return (cob_path, kept_cases)."""
    for _ in range(4):
        text, where = render(name, cases)
        path = os.path.join(workdir, name + ".cob")
        with open(path, "w", encoding="latin-1") as f:
            f.write(text)
        r = subprocess.run(["cobc", "-fsyntax-only", path], capture_output=True, text=True)
        bad = set()
        for m in re.finditer(r":(\d+): error", r.stderr):
            ln = int(m.group(1))
            if ln in where:
                bad.add(where[ln])
        if r.returncode == 0:
            return path, cases
        if not bad:
            raise RuntimeError("cobc rejected the probe program:\n" + r.stderr[-3000:])
        cases = [c for i, c in enumerate(cases) if i not in bad]
    raise RuntimeError("could not build a probe program cobc accepts")
