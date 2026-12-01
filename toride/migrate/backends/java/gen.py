"""IR -> Java source (contract 3). Semantics live in TorideRt.java."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys

from toride.migrate.cobol import ir, parse_file
from toride.migrate.cobol.errors import CobolError, UnsupportedFeature

try:
    from toride import __version__ as _VERSION
except Exception:  # pragma: no cover
    _VERSION = "0"

RUNTIME = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       os.pardir, "runtime", "java", "TorideRt.java")
RUNTIME = os.path.normpath(RUNTIME)

FIG = {"ZERO": "TorideRt.ZERO", "SPACE": "TorideRt.SPACE", "HIGH-VALUE": "TorideRt.HIGH",
       "LOW-VALUE": "TorideRt.LOW", "QUOTE": "TorideRt.QUOTE"}
FIGCHR = {"ZERO": "0", "SPACE": " ", "HIGH-VALUE": "\xff", "LOW-VALUE": "\x00", "QUOTE": '"'}
NUMFUNCS = {"LENGTH", "MOD", "REM", "INTEGER", "INTEGER-PART", "ABS", "MAX", "MIN", "NUMVAL"}
STRFUNCS = {"UPPER-CASE": "fnUpper", "LOWER-CASE": "fnLower", "REVERSE": "fnReverse", "TRIM": "fnTrim"}
JOP = {"=": "==", "<>": "!=", "<": "<", ">": ">", "<=": "<=", ">=": ">="}
CHUNK_NODES = 1200


def jstr(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            # javac translates \uXXXX before lexing, so \u000a / \u000d would end the line
            # inside the string literal; these two need the escape sequences instead
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif 32 <= o < 127:
            out.append(ch)
        else:
            out.append("\\u%04x" % o)
    return '"' + "".join(out) + '"'


def ident(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def jbool(b) -> str:
    return "true" if b else "false"


class Gen:
    def __init__(self, prog: ir.Program, class_name: str, source_lines=None):
        self.p = prog
        self.cls = class_name
        self.src = source_lines or []
        self.out: list[str] = []
        self.ind = 2
        self.tmp = 0
        self.consts: dict[str, str] = {}      # java init expr -> name
        self.const_decl: list[tuple[str, str, str]] = []
        self.fname: dict[int, str] = {}
        used: dict[str, int] = {}
        for it in prog.items:
            used[it.name] = used.get(it.name, 0) + 1
        for it in prog.items:
            base = "f_" + ident(it.name)
            if used[it.name] > 1 or it.is_filler:
                base += "_%d" % it.id
            self.fname[it.id] = base
        self.rname = {rid: "r_" + ident(prog.items[rid].name) + ("_%d" % rid) for rid in prog.records}
        # paragraphs
        self.paras: list[tuple[ir.Section, ir.Paragraph]] = []
        self.sec_range: dict[str, tuple[int, int]] = {}
        self.para_idx: dict[tuple, int] = {}
        for sec in prog.sections:
            paras = sec.paragraphs or [ir.Paragraph(name=None, sentences=[], line=sec.line)]
            first = len(self.paras)
            for par in paras:
                if par.name is not None:
                    self.para_idx.setdefault((sec.name, par.name), len(self.paras))
                self.paras.append((sec, par))
            if sec.name is not None:
                self.sec_range[sec.name] = (first, len(self.paras) - 1)
        self.indexes: dict[str, str] = {}
        for it in prog.items:
            for ix in it.indexes:
                self.indexes[ix] = "ix_" + ident(ix)
        self.cur_sec = None
        self.loop_stack: list[tuple[str, str]] = []
        self.sent_label = None

    # ------------------------------------------------------------ helpers
    def w(self, s: str):
        self.out.append("    " * self.ind + s)

    def t(self, pfx="t") -> str:
        self.tmp += 1
        return "%s%d" % (pfx, self.tmp)

    def const(self, typ: str, expr: str, pfx: str) -> str:
        key = typ + "|" + expr
        if key not in self.consts:
            name = "%s%d" % (pfx, len(self.consts))
            self.consts[key] = name
            self.const_decl.append((typ, name, expr))
        return self.consts[key]

    def unsupported(self, what: str, node=None):
        raise UnsupportedFeature(what + " (Java back end)", getattr(node, "line", 0) or 0)

    def item(self, ref) -> ir.DataItem:
        return self.p.items[ref.item]

    # ------------------------------------------------------------ operands
    def strlit(self, s: str) -> str:
        return self.const("TorideRt.Field", "TorideRt.lit(%s)" % jstr(s), "S")

    def numlit_field(self, n: ir.NumLit) -> str:
        v = n.value
        sign = 0
        if v[0] in "+-":
            sign = -1 if v[0] == "-" else 1
            v = v[1:]
        scale = len(v.split(".")[1]) if "." in v else 0
        digits = v.replace(".", "")
        return self.const("TorideRt.Field", "TorideRt.numLit(%s, %d, %d)" % (jstr(digits), scale, sign), "N")

    def allfield(self, f: ir.Figurative) -> str:
        s = f.literal if f.name == "ALL" else FIGCHR[f.name]
        return self.const("TorideRt.Field", "TorideRt.all(%s)" % jstr(s), "A")

    def dec_const(self, text: str) -> str:
        return self.const("BigDecimal", "new BigDecimal(%s)" % jstr(text), "D")

    def ival(self, e) -> str:
        """Java long expression for an integer-valued COBOL expression."""
        if isinstance(e, ir.NumLit) and e.scale == 0 and "." not in e.value:
            return "%dL" % int(e.value)
        if isinstance(e, ir.IndexRef):
            return self.indexes[e.name]
        if isinstance(e, ir.Ref):
            return "rt.toInt(%s)" % self.fld(e)
        if isinstance(e, ir.BinOp) and e.op in "+-*":
            return "(%s %s %s)" % (self.ival(e.left), e.op, self.ival(e.right))
        return "TorideRt.toInt(%s)" % self.num(e)

    def fld(self, r: ir.Ref, allow_table=False) -> str:
        it = self.item(r)
        s = self.fname[it.id]
        if r.subscripts:
            if len(r.subscripts) != len(it.dims):
                self.unsupported("subscript count mismatch on %s" % it.name, r)
            parts = ["(%s - 1) * %d" % (self.ival(sub), d.stride) for sub, d in zip(r.subscripts, it.dims)]
            s += ".at(%s)" % " + ".join(parts)
        elif it.dims and not allow_table:
            self.unsupported("table item %s without subscripts" % it.name, r)
        if r.refmod_start is not None:
            if r.refmod_length is not None:
                s += ".ref(%s, %s)" % (self.ival(r.refmod_start), self.ival(r.refmod_length))
            else:
                s += ".ref(%s)" % self.ival(r.refmod_start)
        return s

    def is_num(self, e) -> bool:
        if isinstance(e, (ir.NumLit, ir.IndexRef, ir.BinOp, ir.UnaryOp)):
            return True
        if isinstance(e, ir.Ref):
            return self.item(e).category == "numeric" and e.refmod_start is None
        if isinstance(e, ir.FuncCall):
            return e.name in NUMFUNCS
        return False

    def operand(self, e) -> str:
        """Java expression of type TorideRt.Field."""
        if isinstance(e, ir.Ref):
            return self.fld(e)
        if isinstance(e, ir.StrLit):
            return self.strlit(e.value)
        if isinstance(e, ir.NumLit):
            return self.numlit_field(e)
        if isinstance(e, ir.Figurative):
            return self.allfield(e)
        if isinstance(e, ir.FuncCall) and e.name in STRFUNCS:
            a = self.operand(e.args[0])
            if e.name == "TRIM":
                d = 0
                if len(e.args) > 1:
                    d = {"LEADING": 1, "TRAILING": 2}[e.args[1].value]
                return "rt.fnTrim(%s, %d)" % (a, d)
            return "rt.%s(%s)" % (STRFUNCS[e.name], a)
        self.unsupported("%s used as a data operand" % (getattr(e, "name", None) or e.kind), e)

    def num(self, e) -> str:
        """Java expression of type BigDecimal (null = not a number)."""
        if isinstance(e, ir.NumLit):
            return self.dec_const(e.value.lstrip("+"))
        if isinstance(e, ir.Ref):
            return "rt.num(%s)" % self.fld(e)
        if isinstance(e, ir.IndexRef):
            return "TorideRt.dec(%s)" % self.indexes[e.name]
        if isinstance(e, ir.Figurative) and e.name == "ZERO":
            return "BigDecimal.ZERO"
        if isinstance(e, ir.UnaryOp):
            return "TorideRt.neg(%s)" % self.num(e.operand)
        if isinstance(e, ir.BinOp):
            a, b = self.num(e.left), self.num(e.right)
            if e.op == "+":
                return "TorideRt.add(%s, %s)" % (a, b)
            if e.op == "-":
                return "TorideRt.sub(%s, %s)" % (a, b)
            if e.op == "*":
                return "TorideRt.mul(%s, %s)" % (a, b)
            if e.op == "/":
                return "rt.div(%s, %s)" % (a, b)
            if e.op == "**":
                r = e.right
                ok = (isinstance(r, ir.NumLit) and r.scale == 0) or isinstance(r, ir.IndexRef) or \
                     (isinstance(r, ir.Ref) and self.item(r).category == "numeric" and self.item(r).scale == 0
                      and r.refmod_start is None)
                if not ok:
                    self.unsupported("exponentiation with a non-integer exponent", e)
                return "rt.pow(%s, %s)" % (a, b)
        if isinstance(e, ir.FuncCall):
            n = e.name
            if n == "LENGTH":
                a = e.args[0]
                if isinstance(a, ir.Ref):
                    if a.refmod_start is not None:
                        if a.refmod_length is None:
                            self.unsupported("LENGTH of open reference modification", e)
                        return "TorideRt.dec(%s)" % self.ival(a.refmod_length)
                    it = self.item(a)
                    size = it.length * (it.occurs if (it.occurs and not a.subscripts) else 1)
                    return self.dec_const(str(size))
                if isinstance(a, ir.StrLit):
                    return self.dec_const(str(len(a.value)))
                self.unsupported("FUNCTION LENGTH of this argument", e)
            if n in ("MOD", "REM"):
                for a in e.args:
                    if not self.is_num(a):
                        self.unsupported("FUNCTION %s of a non-numeric argument" % n, e)
                if n == "MOD":
                    for a in e.args:
                        if not self.static_int(a):
                            self.unsupported("FUNCTION MOD of a non-integer argument", e)
                return "rt.fn%s(%s, %s)" % (n.capitalize(), self.num(e.args[0]), self.num(e.args[1]))
        self.unsupported("%s in an arithmetic expression" % (getattr(e, "name", None) or e.kind), e)

    def static_int(self, e) -> bool:
        if isinstance(e, ir.NumLit):
            return e.scale == 0
        if isinstance(e, ir.IndexRef):
            return True
        if isinstance(e, ir.Ref):
            it = self.item(e)
            return it.category == "numeric" and it.scale == 0 and e.refmod_start is None
        if isinstance(e, ir.UnaryOp):
            return self.static_int(e.operand)
        if isinstance(e, ir.BinOp) and e.op in "+-*":
            return self.static_int(e.left) and self.static_int(e.right)
        return False

    # ------------------------------------------------------------ conditions
    def cond(self, c) -> str:
        if isinstance(c, ir.Relation):
            return self.rel(c.op, c.left, c.right)
        if isinstance(c, ir.And):
            return "(" + " && ".join(self.cond(x) for x in c.operands) + ")"
        if isinstance(c, ir.Or):
            return "(" + " || ".join(self.cond(x) for x in c.operands) + ")"
        if isinstance(c, ir.Not):
            return "!" + self.paren(self.cond(c.operand))
        if isinstance(c, ir.ClassCond):
            o = self.operand(c.operand)
            if c.cls == "NUMERIC":
                s = "rt.isNumeric(%s)" % o
            else:
                s = "rt.isAlpha(%s, %d)" % (o, {"ALPHABETIC": 0, "ALPHABETIC-UPPER": 1, "ALPHABETIC-LOWER": 2}[c.cls])
            return ("!" + s) if c.negated else s
        if isinstance(c, ir.SignCond):
            op = {"POSITIVE": ">", "NEGATIVE": "<", "ZERO": "=="}[c.sign]
            s = "(TorideRt.ncmp(%s, BigDecimal.ZERO) %s 0)" % (self.num(c.operand), op)
            return ("!" + s) if c.negated else s
        if isinstance(c, ir.CondNameRef):
            it = self.p.items[c.item]
            subj = ir.Ref(item=c.item, name=it.name, subscripts=c.subscripts, line=c.line)
            parts = []
            for vr in it.conditions[c.index].values:
                if vr.high is None:
                    parts.append(self.rel("=", subj, vr.low))
                else:
                    parts.append("(%s && %s)" % (self.rel(">=", subj, vr.low), self.rel("<=", subj, vr.high)))
            return "(" + " || ".join(parts) + ")"
        self.unsupported("condition %s" % c.kind, c)

    @staticmethod
    def paren(s: str) -> str:
        return s if s.startswith("(") and s.endswith(")") else "(" + s + ")"

    def rel(self, op, l, r) -> str:
        calc = (ir.BinOp, ir.UnaryOp, ir.IndexRef)
        lz = isinstance(l, ir.Figurative) and l.name == "ZERO"
        rz = isinstance(r, ir.Figurative) and r.name == "ZERO"
        numeric = isinstance(l, calc) or isinstance(r, calc) or (self.is_num(l) and self.is_num(r)) \
            or (lz and self.is_num(r)) or (rz and self.is_num(l)) \
            or (isinstance(l, ir.FuncCall) and l.name in NUMFUNCS) or (isinstance(r, ir.FuncCall) and r.name in NUMFUNCS)
        if numeric:
            for x, y in ((l, r), (r, l)):
                if isinstance(x, ir.Ref) and isinstance(y, ir.NumLit) and self.item(x).usage == "DISPLAY":
                    it = self.item(x)
                    t = y.value.lstrip("+-")
                    ip, _, fp = t.partition(".")
                    ip, fp = ip.lstrip("0"), fp.rstrip("0")
                    if (ip or fp) and ((y.value.startswith("-") and not it.signed)
                                       or len(ip) > it.digits - it.scale or len(fp) > it.scale):
                        # cobc decides such comparisons at compile time (compare_field_literal)
                        self.unsupported("comparison of %s with a literal outside its range (%s)" % (it.name, y.value))
            for x in (l, r):
                if isinstance(x, (ir.StrLit,)) or (isinstance(x, ir.Figurative) and x.name != "ZERO"):
                    self.unsupported("comparison of an arithmetic expression with a non-numeric operand", x)
            return "(TorideRt.ncmp(%s, %s) %s 0)" % (self.num(l), self.num(r), JOP[op])
        for x in (l, r):
            if isinstance(x, ir.NumLit) and (x.scale or x.signed or not x.value.isdigit()):
                # cobc folds this literal at compile time in a way we do not reproduce
                self.unsupported("comparison of a signed or non-integer literal with a non-numeric operand")
        return "(rt.cmp(%s, %s) %s 0)" % (self.operand(l), self.operand(r), JOP[op])

    # ------------------------------------------------------------ statements
    def comment(self, st):
        line = getattr(st, "line", 0)
        if line and 0 < line <= len(self.src):
            text = self.src[line - 1][6:72].strip().replace("*/", "* /").replace("\\u", "\\ u")
            text = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in text)
            self.w("// line %d: %s" % (line, text))
        elif line:
            self.w("// line %d" % line)

    def block(self, stmts):
        for st in stmts or []:
            self.stmt(st)

    def stmt(self, st):
        self.comment(st)
        m = getattr(self, "s_" + st.kind, None)
        if m is None:
            self.unsupported("statement %s" % st.kind, st)
        m(st)

    def move_to(self, src, dst_ref):
        d = self.fld(dst_ref)
        if isinstance(src, ir.Figurative):
            if src.name == "ALL":
                self.w("rt.moveAllLit(%s, %s);" % (self.allfield(src), d))
            else:
                self.w("rt.moveFig(%s, %s);" % (FIG[src.name], d))
        elif isinstance(src, (ir.StrLit, ir.NumLit)):
            self.move_literal(src, dst_ref, d)
        elif isinstance(src, ir.Ref):
            self.w("rt.move(%s, %s);" % (self.fld(src), d))
        elif isinstance(src, ir.IndexRef):
            self.w("rt.setInt(%s, (int) %s);" % (d, self.indexes[src.name]))
        elif isinstance(src, ir.FuncCall) and src.name in STRFUNCS:
            self.w("rt.cobMove(%s, %s);" % (self.operand(src), d))
        else:
            self.unsupported("MOVE from %s" % (getattr(src, "name", None) or src.kind), dst_ref)

    def move_literal(self, src, dst_ref, d):
        """MOVE literal: reproduce cobc's compile-time folding (cb_build_move_literal)."""
        dit = self.item(dst_ref)
        plain = dst_ref.refmod_start is None
        if isinstance(src, ir.StrLit):
            v = src.value
            if v and v.strip(" ") == "":
                self.w("rt.moveFig(TorideRt.SPACE, %s);" % d)
                return
            digits, scale, sign = v, 0, 0
        else:
            t = src.value
            sign = -1 if t.startswith("-") else (1 if t.startswith("+") else 0)
            t = t.lstrip("+-")
            scale = len(t.split(".")[1]) if "." in t else 0
            digits = t.replace(".", "")
        if plain and dit.category == "numeric":
            if dit.usage == "DISPLAY":
                if dit.scale == scale and not dit.sign_leading and not dit.sign_separate and not dit.blank_when_zero:
                    self.w("rt.moveLitDisplay(%s, %d, %s);" % (self.strlit(digits), sign, d))
                    return
            elif isinstance(src, ir.StrLit) and not src.value.isdigit():
                # cobc folds such literals at compile time in a way we do not reproduce
                self.unsupported("MOVE of a non-numeric literal to a COMP/COMP-3 item", dst_ref)
        if plain and isinstance(src, ir.NumLit) and dit.category in ("group", "alphanumeric", "alphabetic"):
            if dit.length < len(digits) + 16:
                self.w("rt.cobMove(%s, %s);" % (self.strlit(digits), d))
                return
            if dit.category == "group" and sign != 0:
                self.unsupported("MOVE of a signed numeric literal to a large group item", dst_ref)
        self.w("rt.moveLit(%s, %s);" % (self.operand(src), d))

    def s_Move(self, st):
        for tg in st.targets:
            self.move_to(st.source, tg)

    def s_SetCondition(self, st):
        for c in st.conditions:
            it = self.p.items[c.item]
            v = it.conditions[c.index].values[0].low
            self.move_to(v, ir.Ref(item=c.item, name=it.name, subscripts=c.subscripts, line=st.line))

    def s_SetIndex(self, st):
        for tg in st.targets:
            if isinstance(tg, ir.IndexRef):
                n = self.indexes[tg.name]
                v = self.ival(st.value)
                self.w("%s %s (int) (%s);" % (n, {"TO": "=", "UP": "+=", "DOWN": "-="}[st.op], v))
            else:
                if st.op == "TO":
                    if isinstance(st.value, ir.IndexRef):
                        self.w("rt.setInt(%s, %s);" % (self.fld(tg), self.indexes[st.value.name]))
                    else:
                        self.move_to(st.value, tg)
                else:
                    f = self.fld(tg)
                    fn = "add" if st.op == "UP" else "sub"
                    self.w("rt.store(TorideRt.%s(rt.num(%s), %s), %s, false, false);" % (fn, f, self.num(st.value), f))

    def size_tail(self, st):
        if st.on_size_error is not None or st.not_on_size_error is not None:
            self.w("if (rt.err) {")
            self.ind += 1
            self.block(st.on_size_error)
            self.ind -= 1
            self.w("} else {")
            self.ind += 1
            self.block(st.not_on_size_error)
            self.ind -= 1
            self.w("}")

    def keep(self, st) -> str:
        return jbool(st.on_size_error is not None or st.not_on_size_error is not None)

    def arith_targets(self, st, value_of):
        """value_of(target_field_expr) -> BigDecimal java expr."""
        k = self.keep(st)
        for tg in st.targets:
            if isinstance(tg.ref, ir.IndexRef):
                self.unsupported("arithmetic on an index-name", st)
            it = self.item(tg.ref)
            if it.category not in ("numeric", "numeric-edited") or tg.ref.refmod_start is not None:
                self.unsupported("arithmetic target %s is not numeric" % it.name, st)
            f = self.t("f")
            self.w("TorideRt.Field %s = %s;" % (f, self.fld(tg.ref)))
            self.w("rt.store(%s, %s, %s, %s);" % (value_of(f), f, jbool(tg.rounded), k))

    def sum_expr(self, ops):
        s = self.num(ops[0])
        for o in ops[1:]:
            s = "TorideRt.add(%s, %s)" % (s, self.num(o))
        return s

    def arith(self, st, once_expr, combine):
        """once_expr: java expr evaluated once (or None); combine(v, f) -> expr."""
        self.w("{")
        self.ind += 1
        self.w("rt.err = false;")
        v = None
        if once_expr is not None:
            v = self.t("v")
            self.w("BigDecimal %s = %s;" % (v, once_expr))
        self.arith_targets(st, lambda f: combine(v, f))
        self.ind -= 1
        self.w("}")
        self.size_tail(st)

    def s_Add(self, st):
        if st.giving:
            self.arith(st, self.sum_expr(st.operands), lambda v, f: v)
        elif len(st.operands) == 1:
            o = st.operands[0]
            self.arith(st, None, lambda v, f: "TorideRt.add(rt.num(%s), %s)" % (f, self.num(o)))
        else:
            self.arith(st, self.sum_expr(st.operands), lambda v, f: "TorideRt.add(rt.num(%s), %s)" % (f, v))

    def s_Subtract(self, st):
        if st.giving:
            self.arith(st, "TorideRt.sub(%s, %s)" % (self.num(st.minuend), self.sum_expr(st.operands)), lambda v, f: v)
        elif len(st.operands) == 1:
            o = st.operands[0]
            self.arith(st, None, lambda v, f: "TorideRt.sub(rt.num(%s), %s)" % (f, self.num(o)))
        else:
            self.arith(st, self.sum_expr(st.operands), lambda v, f: "TorideRt.sub(rt.num(%s), %s)" % (f, v))

    def s_Multiply(self, st):
        if st.giving:
            self.arith(st, "TorideRt.mul(%s, %s)" % (self.num(st.left), self.num(st.right)), lambda v, f: v)
        else:
            self.arith(st, None, lambda v, f: "TorideRt.mul(rt.num(%s), %s)" % (f, self.num(st.left)))

    def s_Divide(self, st):
        if st.remainder is not None:
            if len(st.targets) != 1:
                self.unsupported("DIVIDE ... REMAINDER with several targets", st)
            tg = st.targets[0]
            k = self.keep(st)
            a, b, q, q3, f, rf = (self.t(x) for x in ("a", "b", "q", "q", "f", "f"))
            self.w("{")
            self.ind += 1
            self.w("rt.err = false;")
            self.w("BigDecimal %s = %s, %s = %s;" % (a, self.num(st.dividend), b, self.num(st.divisor)))
            self.w("BigDecimal %s = rt.div(%s, %s);" % (q, a, b))
            self.w("if (%s == null) { rt.err = true; } else {" % q)
            self.ind += 1
            self.w("TorideRt.Field %s = %s;" % (f, self.fld(tg.ref)))
            self.w("rt.store(%s, %s, %s, %s);" % (q, f, jbool(tg.rounded), k))
            self.w("BigDecimal %s = %s.setScale(%s.scale, java.math.RoundingMode.DOWN);" % (q3, q, f))
            self.w("TorideRt.Field %s = %s;" % (rf, self.fld(st.remainder)))
            self.w("rt.store(%s.subtract(%s.multiply(%s)), %s, false, %s);" % (a, q3, b, rf, k))
            self.ind -= 1
            self.w("}")
            self.ind -= 1
            self.w("}")
            self.size_tail(st)
        elif st.giving:
            self.arith(st, "rt.div(%s, %s)" % (self.num(st.dividend), self.num(st.divisor)), lambda v, f: v)
        else:
            self.arith(st, None, lambda v, f: "rt.div(rt.num(%s), %s)" % (f, self.num(st.divisor)))

    def s_Compute(self, st):
        self.arith(st, self.num(st.expr), lambda v, f: v)

    def s_If(self, st):
        self.w("if %s {" % self.paren(self.cond(st.cond)))
        self.ind += 1
        self.block(st.then)
        self.ind -= 1
        if st.else_ is not None:
            self.w("} else {")
            self.ind += 1
            self.block(st.else_)
            self.ind -= 1
        self.w("}")

    def when_obj(self, subj, obj) -> str:
        if obj.mode == "any":
            return "true"
        if subj.mode == "expr":
            if obj.mode != "value":
                self.unsupported("EVALUATE object %s for an expression subject" % obj.mode)
            if obj.high is None:
                s = self.rel("=", subj.value, obj.value)
            else:
                s = "(%s && %s)" % (self.rel(">=", subj.value, obj.value), self.rel("<=", subj.value, obj.high))
            return ("!" + s) if obj.negated else s
        if subj.mode == "true":
            sv = "true"
        elif subj.mode == "false":
            sv = "false"
        else:
            sv = self.cond(subj.value)
        if obj.mode == "true":
            ov = "true"
        elif obj.mode == "false":
            ov = "false"
        elif obj.mode == "cond":
            ov = self.cond(obj.value)
        else:
            self.unsupported("EVALUATE object %s for a condition subject" % obj.mode)
        if obj.negated:
            ov = "!" + self.paren(ov)
        if sv == "true":
            return ov
        if sv == "false":
            return "!" + self.paren(ov)
        return "(%s == %s)" % (self.paren(sv), self.paren(ov))

    def s_Evaluate(self, st):
        first = True
        for wc in st.whens:
            alts = []
            for alt in wc.alternatives:
                if len(alt) != len(st.subjects):
                    self.unsupported("EVALUATE with mismatched WHEN objects", st)
                alts.append("(" + " && ".join(self.when_obj(s, o) for s, o in zip(st.subjects, alt)) + ")")
            c = " || ".join(alts)
            self.w(("if (%s) {" if first else "} else if (%s) {") % c)
            first = False
            self.ind += 1
            self.block(wc.body)
            self.ind -= 1
        if st.other is not None:
            if first:
                self.w("{")
            else:
                self.w("} else {")
            self.ind += 1
            self.block(st.other)
            self.ind -= 1
        if not (first and st.other is None):
            self.w("}")

    def proc_range(self, target, thru):
        def rng(pr):
            if pr.is_section:
                if pr.name not in self.sec_range:
                    self.unsupported("unknown section %s" % pr.name)
                return self.sec_range[pr.name]
            k = (pr.section, pr.name)
            if k not in self.para_idx:
                self.unsupported("unknown paragraph %s" % pr.name)
            return (self.para_idx[k], self.para_idx[k])
        a = rng(target)
        b = rng(thru) if thru is not None else a
        return a[0], b[1]

    def vary_set(self, var, value):
        if isinstance(var, ir.IndexRef):
            self.w("%s = (int) (%s);" % (self.indexes[var.name], self.ival(value)))
        else:
            self.move_to(value, var)

    def vary_step(self, var, step):
        if isinstance(var, ir.IndexRef):
            self.w("%s += (int) (%s);" % (self.indexes[var.name], self.ival(step)))
        else:
            f = self.fld(var)
            self.w("rt.store(TorideRt.add(rt.num(%s), %s), %s, false, false);" % (f, self.num(step), f))

    def s_Perform(self, st):
        if st.target is not None:
            a, b = self.proc_range(st.target, st.thru)

            def body():
                self.w("perform(%d, %d);" % (a, b))
            inline = False
        else:
            def body():
                self.block(st.body)
            inline = True
        if st.times is None and st.until is None and not st.varying:
            if inline:
                lab, blab = self.t("L"), self.t("B")
                self.w("%s: do { %s: {" % (lab, blab))
                self.ind += 1
                self.loop_stack.append((lab, blab))
                body()
                self.loop_stack.pop()
                self.ind -= 1
                self.w("} } while (false);")
            else:
                body()
            return
        lab, blab = self.t("L"), self.t("B")

        def run_body():
            self.w("%s: {" % blab)
            self.ind += 1
            if inline:
                self.loop_stack.append((lab, blab))
            body()
            if inline:
                self.loop_stack.pop()
            self.ind -= 1
            self.w("}")
        if st.times is not None:
            n = self.t("n")
            if isinstance(st.times, ir.Ref):
                cnt = "rt.toInt(%s)" % self.fld(st.times)
            else:
                cnt = "(int) " + self.ival(st.times)
            self.w("%s: for (int %s = %s; %s > 0; %s--) {" % (lab, n, cnt, n, n))
            self.ind += 1
            run_body()
            self.ind -= 1
            self.w("}")
            return
        if st.until is not None:
            self.w("%s: for (;;) {" % lab)
            self.ind += 1
            if not st.test_after:
                self.w("if %s break;" % self.paren(self.cond(st.until)))
            run_body()
            if st.test_after:
                self.w("if %s break;" % self.paren(self.cond(st.until)))
            self.ind -= 1
            self.w("}")
            return
        vs = st.varying
        if not st.test_after:
            for v in vs:
                self.vary_set(v.var, v.start)

            def level(i):
                l = lab if i == 0 else self.t("L")
                self.w("%s: for (;;) {" % l)
                self.ind += 1
                self.w("if %s break;" % self.paren(self.cond(vs[i].until)))
                if i + 1 < len(vs):
                    level(i + 1)
                else:
                    run_body()
                self.vary_step(vs[i].var, vs[i].step)
                if i + 1 < len(vs):
                    self.vary_set(vs[i + 1].var, vs[i + 1].start)
                self.ind -= 1
                self.w("}")
            if len(vs) > 1 and inline:
                # EXIT PERFORM must leave all levels: lab is the outermost loop
                pass
            level(0)
        else:
            self.vary_set(vs[0].var, vs[0].start)

            def level(i):
                l = lab if i == 0 else self.t("L")
                self.w("%s: for (;;) {" % l)
                self.ind += 1
                if i + 1 < len(vs):
                    self.vary_set(vs[i + 1].var, vs[i + 1].start)
                    level(i + 1)
                else:
                    run_body()
                self.w("if %s break;" % self.paren(self.cond(vs[i].until)))
                self.vary_step(vs[i].var, vs[i].step)
                self.ind -= 1
                self.w("}")
            level(0)

    def s_GoTo(self, st):
        a, _ = self.proc_range(st.target, None)
        self.w("if (true) return %d;" % a)

    def s_Exit(self, st):
        if st.what in ("EXIT", "PROGRAM"):
            return
        if st.what == "PARAGRAPH":
            self.w("if (true) return -1;")
        elif st.what == "SECTION":
            if self.cur_sec is None or self.cur_sec not in self.sec_range:
                self.unsupported("EXIT SECTION outside a section", st)
            self.w("if (true) return %d;" % -(self.sec_range[self.cur_sec][1] + 2))
        elif st.what in ("PERFORM", "PERFORM CYCLE"):
            if not self.loop_stack:
                self.unsupported("EXIT PERFORM outside an inline PERFORM", st)
            lab, blab = self.loop_stack[-1]
            self.w("if (true) break %s;" % (lab if st.what == "PERFORM" else blab))
        else:
            self.unsupported("EXIT %s" % st.what, st)

    def s_Continue(self, st):
        pass

    def s_NextSentence(self, st):
        self.w("if (true) break %s;" % self.sent_label)

    def s_StopRun(self, st):
        if st.returning is None:
            self.w("if (true) throw rt.stop(rt.toInt(%s));" % self.fname[self.p.return_code])
        elif isinstance(st.returning, ir.Ref):
            self.w("if (true) throw rt.stop(rt.toInt(%s));" % self.fld(st.returning))
        else:
            self.w("if (true) throw rt.stop(%s);" % self.ival(st.returning))

    def s_Display(self, st):
        items = []
        for x in st.items:
            if isinstance(x, (ir.IndexRef,)) or (isinstance(x, ir.FuncCall) and x.name not in STRFUNCS):
                self.unsupported("DISPLAY of %s" % (getattr(x, "name", None) or x.kind), st)
            if isinstance(x, ir.Figurative) and x.name == "ALL":
                items.append(self.strlit(x.literal))
            else:
                items.append(self.operand(x))
        self.w("rt.display(%s, %s%s);" % (jbool(not st.no_advancing), jbool(st.upon == "STDERR"),
                                          "".join(", " + i for i in items)))

    def s_Accept(self, st):
        self.w("rt.accept(%s);" % self.fld(st.target))

    def overflow_tail(self, st):
        if st.on_overflow is not None or st.not_on_overflow is not None:
            self.w("if (rt.err) {")
            self.ind += 1
            self.block(st.on_overflow)
            self.ind -= 1
            self.w("} else {")
            self.ind += 1
            self.block(st.not_on_overflow)
            self.ind -= 1
            self.w("}")

    def s_StringStmt(self, st):
        self.w("rt.stringInit(%s, %s);" % (self.fld(st.into), self.fld(st.pointer) if st.pointer else "null"))
        for s in st.sources:
            self.w("rt.stringDelimited(%s);" % ("null" if s.delimiter is None else self.operand(s.delimiter)))
            self.w("rt.stringAppend(%s);" % self.operand(s.value))
        self.w("rt.stringFinish();")
        self.overflow_tail(st)

    def s_Unstring(self, st):
        self.w("rt.unstringInit(%s, %s);" % (self.fld(st.source), self.fld(st.pointer) if st.pointer else "null"))
        for d in st.delimiters:
            self.w("rt.unstringDelimited(%s, %s);" % (self.operand(d.value), jbool(d.all)))
        for i in st.intos:
            self.w("rt.unstringInto(%s, %s, %s);" % (
                self.fld(i.target), self.fld(i.delimiter_in) if i.delimiter_in else "null",
                self.fld(i.count_in) if i.count_in else "null"))
        if st.tallying is not None:
            self.w("rt.unstringTallying(%s);" % self.fld(st.tallying))
        self.w("rt.unstringFinish();")
        self.overflow_tail(st)

    def insp_bound(self, b):
        self.w("rt.inspectStart();")
        if b is not None:
            if b.before is not None:
                self.w("rt.inspectBefore(%s);" % self.operand(b.before))
            if b.after is not None:
                self.w("rt.inspectAfter(%s);" % self.operand(b.after))

    def s_Inspect(self, st):
        modes = {"ALL": 0, "LEADING": 1, "FIRST": 2, "TRAILING": 3}
        tf = self.t("f")
        self.w("{")
        self.ind += 1
        self.w("TorideRt.Field %s = %s;" % (tf, self.fld(st.target)))
        if st.tallying:
            self.w("rt.inspectInit(%s, false);" % tf)
            for tl in st.tallying:
                self.insp_bound(tl.bound)
                if tl.mode == "CHARACTERS":
                    self.w("rt.inspectCharacters(%s);" % self.fld(tl.counter))
                else:
                    self.w("rt.inspect(%d, %s, %s);" % (modes[tl.mode], self.fld(tl.counter), self.operand(tl.value)))
            self.w("rt.inspectFinish();")
        if st.replacing:
            self.w("rt.inspectInit(%s, true);" % tf)
            for rp in st.replacing:
                self.insp_bound(rp.bound)
                if rp.mode == "CHARACTERS":
                    self.w("rt.inspectCharacters(%s);" % self.operand(rp.by))
                else:
                    self.w("rt.inspect(%d, %s, %s);" % (modes[rp.mode], self.operand(rp.by), self.operand(rp.value)))
            self.w("rt.inspectFinish();")
        if st.converting is not None:
            cv = st.converting
            self.w("rt.inspectInit(%s, false);" % tf)
            self.insp_bound(cv.bound)
            self.w("rt.inspectConverting(%s, %s);" % (self.operand(cv.source), self.operand(cv.to)))
            self.w("rt.inspectFinish();")
        self.ind -= 1
        self.w("}")

    def s_Initialize(self, st):
        for tg in st.targets:
            it = self.item(tg)
            if tg.refmod_start is not None:
                self.unsupported("INITIALIZE with reference modification", st)
            base = self.fld(tg, allow_table=True)
            self.init_item(it, base, top=True, own_dims=len(it.dims) if tg.subscripts else 0, values=False)

    def init_item(self, it, base_delta_expr, top, own_dims, values):
        """Emit initialisation of item ``it``. base_delta_expr: for top the Field
        expression of the item itself; loops are generated for nested OCCURS."""
        self._init_walk(it, top_field=base_delta_expr, top_item=it, skip_dims=own_dims, values=values, first=True)

    def _init_walk(self, it, top_field, top_item, skip_dims, values, first):
        if not first and (it.redefines is not None):
            return
        if not first and it.is_filler and not values:
            return
        if values and it.value is not None:
            self._init_emit(it, top_field, top_item, skip_dims, ("value", it.value))
            return
        if it.category == "group":
            for cid in it.children:
                self._init_walk(self.p.items[cid], top_field, top_item, skip_dims, values, False)
            return
        self._init_emit(it, top_field, top_item, skip_dims, ("default", None))

    def _init_emit(self, it, top_field, top_item, skip_dims, what):
        dims = it.dims[skip_dims:]
        if it.id == top_item.id:
            f = top_field
            dims = it.dims[skip_dims:] if not top_field.endswith(")") else []
            if "(" not in top_field:
                dims = it.dims
        else:
            f = self.fname[it.id]
        loops = []
        delta = []
        if it.id != top_item.id and top_field != self.fname[top_item.id]:
            # subscripted group target: shift children by the same displacement
            m = re.match(r"^[A-Za-z0-9_]+\.at\((.*)\)$", top_field)
            if not m:
                self.unsupported("INITIALIZE of this operand")
            delta.append(m.group(1))
        for d in dims:
            v = self.t("i")
            loops.append((v, d.count))
            delta.append("%s * %d" % (v, d.stride))
        for v, n in loops:
            self.w("for (int %s = 0; %s < %d; %s++) {" % (v, v, n, v))
            self.ind += 1
        fe = f + (".at(%s)" % " + ".join(delta) if delta else "")
        kind, val = what
        if kind == "value":
            if isinstance(val, ir.Figurative):
                if val.name == "ALL":
                    self.w("rt.moveAllLit(%s, %s);" % (self.allfield(val), fe))
                else:
                    self.w("rt.moveFig(%s, %s);" % (FIG[val.name], fe))
            elif isinstance(val, ir.StrLit) and it.category != "numeric":
                self.w("rt.cobMove(%s, %s.ref(1));" % (self.strlit(val.value), fe))
            elif isinstance(val, ir.NumLit) and it.category == "numeric":
                self.w("rt.cobMove(%s, %s);" % (self.numlit_field(val), fe))
            else:
                self.unsupported("VALUE of this kind on %s (%s)" % (it.name, it.category))
        else:
            if it.category in ("numeric", "numeric-edited"):
                self.w("rt.moveFig(TorideRt.ZERO, %s);" % fe)
            else:
                self.w("rt.moveFig(TorideRt.SPACE, %s);" % fe)
        for _ in loops:
            self.ind -= 1
            self.w("}")

    def fh(self, name: str) -> str:
        return "fh_" + ident(name)

    def s_Open(self, st):
        for o in st.files:
            self.w("%s.open(%d);" % (self.fh(o.file), {"INPUT": 1, "OUTPUT": 2, "EXTEND": 3}[o.mode]))

    def s_Close(self, st):
        for f in st.files:
            self.w("%s.close();" % self.fh(f))

    def s_Read(self, st):
        r = self.t("r")
        self.w("{")
        self.ind += 1
        self.w("int %s = %s.read(%s);" % (r, self.fh(st.file), jbool(st.at_end is not None)))
        self.w("if (%s == 0) {" % r)
        self.ind += 1
        if st.into is not None:
            self.w("rt.move(rec_%s, %s);" % (ident(st.file), self.fld(st.into)))
        self.block(st.not_at_end)
        self.ind -= 1
        if st.at_end is not None:
            self.w("} else if (%s == 1) {" % r)
            self.ind += 1
            self.block(st.at_end)
            self.ind -= 1
        self.w("}")
        self.ind -= 1
        self.w("}")

    def s_Write(self, st):
        if st.from_ is not None:
            self.move_to(st.from_, st.record)
        self.w("%s.write(%s);" % (self.fh(st.file), self.fld(st.record)))

    def s_Search(self, st):
        self.unsupported("SEARCH", st)

    # ------------------------------------------------------------ program
    def count(self, node) -> int:
        return sum(1 for _ in ir.walk(node))

    def gen_paragraph(self, idx, sec, par, methods):
        name = "p%d_%s" % (idx, ident(par.name or (sec.name or "MAIN")))
        self.cur_sec = sec.name
        units = []
        for sen in par.sentences:
            has_ns = any(isinstance(n, ir.NextSentence) for n in ir.walk(sen))
            if has_ns:
                units.append(("sent", sen.statements))
            else:
                units.extend(("stmt", [s]) for s in sen.statements)
        chunks, cur, size = [], [], 0
        for u in units:
            n = self.count(u[1])
            if cur and size + n > CHUNK_NODES:
                chunks.append(cur)
                cur, size = [], 0
            cur.append(u)
            size += n
        chunks.append(cur)
        saved = self.out
        names = []
        for ci, ch in enumerate(chunks):
            self.out = []
            self.ind = 1
            mname = name if len(chunks) == 1 else "%s_part%d" % (name, ci)
            names.append(mname)
            self.w("private int %s() {" % mname)
            self.ind = 2
            for kind, stmts in ch:
                if kind == "sent":
                    self.sent_label = self.t("S")
                    self.w("%s: {" % self.sent_label)
                    self.ind += 1
                    self.block(stmts)
                    self.ind -= 1
                    self.w("}")
                else:
                    self.block(stmts)
            self.w("return %s;" % ("-1" if len(chunks) == 1 else "CONT"))
            self.ind = 1
            self.w("}")
            methods.append("\n".join(self.out))
        if len(chunks) > 1:
            self.out = []
            self.ind = 1
            self.w("private int %s() {" % name)
            self.ind = 2
            self.w("int r;")
            for mn in names:
                self.w("if ((r = %s()) != CONT) return r;" % mn)
            self.w("return -1;")
            self.ind = 1
            self.w("}")
            methods.append("\n".join(self.out))
        self.out = saved
        title = "%s%s" % ((sec.name + " SECTION / ") if sec.name else "", par.name or "(unnamed)")
        return name, title

    def field_ctor(self, it) -> str:
        buf = self.rname[it.record]
        o, n = it.offset, it.length
        if it.category == "group":
            return "TorideRt.group(%s, %d, %d)" % (buf, o, n)
        if it.category in ("alphanumeric", "alphabetic"):
            return "TorideRt.alnum(%s, %d, %d, %s)" % (buf, o, n, jbool(it.justified_right))
        if it.category == "numeric":
            if it.usage == "DISPLAY":
                return "TorideRt.display(%s, %d, %d, %d, %d, %s, %s, %s, %s)" % (
                    buf, o, n, it.digits, it.scale, jbool(it.signed), jbool(it.sign_leading),
                    jbool(it.sign_separate), jbool(it.blank_when_zero))
            if it.usage == "COMP":
                return "TorideRt.binary(%s, %d, %d, %d, %d, %s)" % (buf, o, n, it.digits, it.scale, jbool(it.signed))
            if it.usage == "COMP-3":
                return "TorideRt.packed(%s, %d, %d, %d, %d, %s)" % (buf, o, n, it.digits, it.scale, jbool(it.signed))
            self.unsupported("USAGE %s" % it.usage, it)
        if it.category in ("numeric-edited", "alphanumeric-edited"):
            num = it.category == "numeric-edited"
            if num:
                digits = sum(1 for c in it.pic_expanded if c in "9Z*")
                # digits/scale as cobc counts them for the picture
                digits, scale = it.digits, it.scale
            else:
                digits = scale = 0
            return "TorideRt.edited(%s, %d, %d, %s, %d, %d, %s, %s, %s, %s)" % (
                buf, o, n, jbool(num), digits, scale, jbool(it.signed), jbool(it.justified_right),
                jbool(it.blank_when_zero), jstr(it.pic_expanded))
        self.unsupported("category %s" % it.category, it)

    def generate(self) -> str:
        p = self.p
        for f in p.files:
            if f.organization != "LINE SEQUENTIAL":
                self.unsupported("ORGANIZATION %s (only LINE SEQUENTIAL)" % f.organization, f)
            if f.assign_item is not None:
                self.unsupported("ASSIGN TO data item", f)
        methods: list[str] = []
        pnames = []
        for idx, (sec, par) in enumerate(self.paras):
            pnames.append(self.gen_paragraph(idx, sec, par, methods))
        # initial values
        self.out = []
        self.ind = 2
        for rid in p.records:
            root = p.items[rid]
            if root.section != "WORKING-STORAGE":
                continue
            self._init_walk(root, self.fname[rid], root, 0, True, True)
        init_lines = self.out
        # declarations
        decl = []
        setup = []
        for rid in p.records:
            decl.append("    private final byte[] %s = new byte[%d];" % (self.rname[rid], p.items[rid].storage_length))
        for it in p.items:
            decl.append("    private TorideRt.Field %s; // %02d %s%s" % (
                self.fname[it.id], it.level, it.name, (" PIC " + it.pic) if it.pic else ""))
            setup.append("        %s = %s;" % (self.fname[it.id], self.field_ctor(it)))
        for f in p.files:
            rec = p.items[f.records[0]]
            decl.append("    private TorideRt.Field rec_%s;" % ident(f.name))
            decl.append("    private TorideRt.FileH %s;" % self.fh(f.name))
            setup.append("        rec_%s = TorideRt.group(%s, 0, %d);" % (ident(f.name), self.rname[rec.record], f.record_length))
            st = "null"
            if f.status is not None:
                st = self.fld(f.status)
            setup.append("        %s = rt.file(%s, %s, rec_%s, %s);" % (self.fh(f.name), jstr(f.name), jstr(f.assign), ident(f.name), st))
        for ix, jn in self.indexes.items():
            decl.append("    private int %s = 1; // index-name %s" % (jn, ix))
        for typ, name, expr in self.const_decl:
            decl.append("    private %s %s;" % (typ, name))
            setup.append("        %s = %s;" % (name, expr))
        o = []
        o.append("// Generated by toride %s (rule-based COBOL -> Java translator). DO NOT EDIT." % _VERSION)
        o.append("// Source: %s (PROGRAM-ID %s)" % (_safe_text(p.source_name), _safe_text(p.program_id)))
        o.append("// Behavioural equivalence with the original is NOT proven; it holds only as far as")
        o.append("// it has been verified by differential testing against the cobc-built program.")
        o.append("import java.math.BigDecimal;")
        o.append("")
        o.append("public final class %s {" % self.cls)
        o.append("    private static final int CONT = Integer.MIN_VALUE;")
        o.append("    private final TorideRt rt;")
        o.extend(decl)
        o.append("")
        o.append("    private %s(java.io.InputStream stdin, java.io.PrintStream stdout, java.nio.file.Path workDir) {" % self.cls)
        o.append("        rt = new TorideRt(stdin, stdout, workDir);")
        chunks = [setup[i:i + 150] for i in range(0, len(setup), 150)]
        ichunks = [init_lines[i:i + 150] for i in range(0, len(init_lines), 150)]
        # keep loops intact: re-chunk init on balanced braces
        ichunks = []
        cur, depth = [], 0
        for ln in init_lines:
            cur.append(ln)
            depth += ln.count("{") - ln.count("}")
            if depth == 0 and len(cur) >= 150:
                ichunks.append(cur)
                cur = []
        if cur:
            ichunks.append(cur)
        for i in range(len(chunks)):
            o.append("        setup%d();" % i)
        for i in range(len(ichunks)):
            o.append("        init%d();" % i)
        o.append("    }")
        for i, ch in enumerate(chunks):
            o.append("    private void setup%d() {" % i)
            o.extend(ch)
            o.append("    }")
        for i, ch in enumerate(ichunks):
            o.append("    private void init%d() {" % i)
            o.extend(ch)
            o.append("    }")
        o.append("")
        o.append("    /** Entry point (contract 3): fresh state per call; the JVM is never terminated here. */")
        o.append("    public static int run(java.io.InputStream stdin, java.io.PrintStream stdout, java.nio.file.Path workDir) {")
        o.append("        %s m = new %s(new java.io.BufferedInputStream(stdin), stdout, workDir);" % (self.cls, self.cls))
        o.append("        int rc;")
        o.append("        try {")
        o.append("            m.perform(0, -1);")
        o.append("            rc = 0;")
        o.append("        } catch (TorideRt.Stop s) {")
        o.append("            rc = s.rc;")
        o.append("        } finally {")
        o.append("            m.rt.finish();")
        o.append("        }")
        o.append("        return rc;")
        o.append("    }")
        o.append("")
        o.append("    public static void main(String[] args) {")
        o.append("        java.io.PrintStream out = new java.io.PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.out), false);")
        o.append("        int rc = run(System.in, out, java.nio.file.Paths.get(\"\").toAbsolutePath());")
        o.append("        out.flush();")
        o.append("        System.exit(rc);")
        o.append("    }")
        o.append("")
        o.append("    /** PERFORM first THRU last: run paragraphs until the end of paragraph 'end' is reached. */")
        o.append("    private void perform(int pc, int end) {")
        o.append("        for (;;) {")
        o.append("            int r = step(pc);")
        o.append("            if (r >= 0) { pc = r; continue; }          // GO TO")
        o.append("            if (r != -1) pc = -r - 2;                  // EXIT SECTION: as if that paragraph ended")
        o.append("            if (pc == end) return;")
        o.append("            pc++;")
        o.append("            if (pc >= %d) throw rt.stop(rt.toInt(%s)); // fell off the end of the program" % (len(self.paras), self.fname[p.return_code]))
        o.append("        }")
        o.append("    }")
        o.append("")
        o.append("    private int step(int pc) {")
        o.append("        switch (pc) {")
        for i, (n, title) in enumerate(pnames):
            o.append("        case %d: return %s(); // %s" % (i, n, title))
        o.append("        default: throw new IllegalStateException(\"bad paragraph index \" + pc);")
        o.append("        }")
        o.append("    }")
        o.append("")
        for i, m in enumerate(methods):
            o.append(m)
            o.append("")
        o.append("}")
        return "\n".join(o) + "\n"


def generate(program: ir.Program, out_dir: str, class_name: str = "Main", source_lines=None) -> str:
    """Write ``<class_name>.java`` and a copy of TorideRt.java into out_dir; return the path of the former."""
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", class_name):
        raise ValueError("bad class name")
    text = Gen(program, class_name, source_lines).generate()
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, class_name + ".java")
    with open(path, "w", encoding="ascii") as f:
        f.write(text)
    shutil.copyfile(RUNTIME, os.path.join(out_dir, "TorideRt.java"))
    return path


def translate_file(cobol_path: str, out_dir: str, class_name: str = "Main") -> str:
    prog = parse_file(cobol_path)
    with open(cobol_path, "r", encoding="latin-1") as f:
        lines = f.read().split("\n")
    return generate(prog, out_dir, class_name, lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m toride.migrate.backends.java",
                                 description="Translate a COBOL program to Java (rule-based).")
    ap.add_argument("source")
    ap.add_argument("-o", "--out-dir", required=True)
    ap.add_argument("--class-name", default="Main")
    a = ap.parse_args(argv)
    try:
        path = translate_file(a.source, a.out_dir, a.class_name)
    except UnsupportedFeature as e:
        print("%s: %s" % (a.source, e), file=sys.stderr)
        return 2
    except CobolError as e:
        print("%s: parse error: %s" % (a.source, e), file=sys.stderr)
        return 1
    print(path)
    return 0


def _safe_text(s):
    """Text copied into comments of generated code: keep only harmless characters."""
    import re
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(s))
