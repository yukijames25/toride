"""Differential check of condition/expression parsing against cobc.

The conditions are compiled and run with the real compiler for several value
combinations; the IR (after abbreviation expansion, operator normalisation and
precedence handling) is evaluated by a tiny evaluator here and must agree.
"""
import itertools
import subprocess
from fractions import Fraction

from toride.migrate.cobol import parse_source

from cobol_fe_util import compile_cobol, need_cobc, wrap

CONDITIONS = [
    "A = 1 OR 2 OR 3",
    "A = 2 OR > 0 AND < 3",
    "A NOT = 2 AND 3",
    "A NOT = 2 OR 3",
    "A = 1 AND NOT B",
    "A = 2 OR NOT > 1",
    "A > B AND C",
    "A < B AND C OR A",
    "A = B OR C = 1 OR 2",
    "A NOT > B OR C",
    "A NOT < B AND NOT > C",
    "NOT A = 1 OR 2",
    "NOT (A = 1 OR 2)",
    "A = 1 OR NOT 2 AND 3",
    "NOT A = B AND C",
    "A = B AND NOT < C OR A",
    "A > B OR A = C AND B = C",
    "(A > B OR A = C) AND B = C",
    "A IS NOT GREATER THAN B AND A IS NOT LESS THAN C",
    "A GREATER THAN OR EQUAL TO B OR LESS THAN C",
    "A LESS THAN OR EQUAL TO B AND GREATER THAN OR EQUAL C",
    "A EQUAL TO B OR A EQUALS C",
    "A + B * C = 7 OR A * B + C = 5",
    "A - B - C = -4 OR (A - B) * C < 0",
    "A ** 2 + B ** 2 = C ** 2 + 1",
    "- A ** 2 + 10 > B * C",
    "2 ** B ** C > 60",
    "(A + B) * (C - 1) / 2 >= A + 1",
    "A IS POSITIVE AND B IS NOT ZERO AND C NOT NEGATIVE",
    "A = 1 AND B IS POSITIVE",
    "A = 2 OR C IS ZERO",
    "NOT A IS POSITIVE OR A - 1 = 0 AND C IS NOT NEGATIVE",
    "A = 1 AND (B = 2 OR 3) AND C NOT = 1",
    "A < B AND B < C OR A > B AND B > C",
]
VALUES = [v for v in itertools.product((1, 2, 3), repeat=3)][::2]

DATA = ("       01 A PIC S9(3).\n       01 B PIC S9(3).\n       01 C PIC S9(3).\n"
        "       01 I PIC 9(3).\n")


def ev(n, env):
    k = n.kind
    if k == "NumLit":
        return Fraction(n.value)
    if k == "Ref":
        return Fraction(env[n.name])
    if k == "UnaryOp":
        return -ev(n.operand, env)
    if k == "BinOp":
        l, r = ev(n.left, env), ev(n.right, env)
        return {"+": lambda: l + r, "-": lambda: l - r, "*": lambda: l * r,
                "/": lambda: l / r, "**": lambda: l ** r}[n.op]()
    if k == "Relation":
        l, r = ev(n.left, env), ev(n.right, env)
        return {"=": l == r, "<>": l != r, "<": l < r, ">": l > r,
                "<=": l <= r, ">=": l >= r}[n.op]
    if k == "SignCond":
        v = ev(n.operand, env)
        res = {"ZERO": v == 0, "POSITIVE": v > 0, "NEGATIVE": v < 0}[n.sign]
        return res != n.negated
    if k == "And":
        return all(ev(x, env) for x in n.operands)
    if k == "Or":
        return any(ev(x, env) for x in n.operands)
    if k == "Not":
        return not ev(n.operand, env)
    raise AssertionError(k)


def test_conditions_agree_with_cobc(tmp_path):
    need_cobc()
    body = ["       MAIN-PARA.\n"]
    for a, b, c in VALUES:
        body.append(f"           MOVE {a} TO A MOVE {b} TO B MOVE {c} TO C\n")
        body.append("           PERFORM CHECKS.\n")
    body.append("           STOP RUN.\n       CHECKS.\n")
    for cnd in CONDITIONS:
        words = cnd.split()
        body.append("           IF " + words[0] + "\n")
        for w in words[1:]:
            body.append("              " + w + "\n")
        body.append("               DISPLAY \"T\" NO ADVANCING\n")
        body.append("           ELSE\n               DISPLAY \"F\" NO ADVANCING.\n")
    body.append("           DISPLAY \" \".\n")
    text = wrap("".join(body), DATA)
    src = tmp_path / "cond.cob"
    src.write_text(text)
    r = compile_cobol(str(src), str(tmp_path / "cond"))
    assert r.returncode == 0, r.stderr
    out = subprocess.run([str(tmp_path / "cond")], capture_output=True, text=True,
                         timeout=60).stdout.split("\n")
    prog = parse_source(text)
    checks = [p for p in prog.sections[0].paragraphs if p.name == "CHECKS"][0]
    ifs = [st for st in checks.statements if st.kind == "If"]
    assert len(ifs) == len(CONDITIONS)
    seen = set()
    for (a, b, c), line in zip(VALUES, out):
        env = {"A": a, "B": b, "C": c}
        mine = "".join("T" if ev(st.cond, env) else "F" for st in ifs)
        for cnd, m, o in zip(CONDITIONS, mine, line.strip()):
            assert m == o, f"{cnd!r} with {env}: cobc={o} ir={m}"
        assert len(line.strip()) == len(CONDITIONS)
        seen.update(line.strip())
    assert seen == {"T", "F"}
