"""Rule-based COBOL -> Python back end (IR -> one Python module + toride_rt.py).

Public API::

    generate(program, out_dir, module_name=None) -> path of the generated .py
    translate_file(cobol_path, out_dir) -> path of the generated .py

See docs/BACKEND_PYTHON.md for the translation scheme.  Anything that cannot
be translated faithfully raises ``UnsupportedFeature`` - never a guess.
"""
from __future__ import annotations

import os
import re
import shutil

from toride.migrate.cobol import ir, parse_source
from toride.migrate.cobol.errors import UnsupportedFeature
from toride.migrate.runtime.python import toride_rt as rt

try:
    from toride import __version__ as TORIDE_VERSION
except Exception:  # pragma: no cover
    TORIDE_VERSION = "unknown"

RUNTIME_PATH = os.path.abspath(rt.__file__)
if RUNTIME_PATH.endswith(".pyc"):
    RUNTIME_PATH = RUNTIME_PATH[:-1]

_CAT = {"group": "G", "numeric": "N", "alphanumeric": "X", "alphabetic": "A",
        "numeric-edited": "E", "alphanumeric-edited": "Z"}
_USAGE = {"DISPLAY": "D", "COMP": "B", "COMP-3": "P"}
_PYOP = {"=": "==", "<>": "!=", "<": "<", ">": ">", "<=": "<=", ">=": ">="}
_NUM_FUNCS = {"LENGTH", "MOD", "REM", "INTEGER", "INTEGER-PART", "ABS", "NUMVAL", "MAX", "MIN"}
_STR_FUNCS = {"UPPER-CASE", "LOWER-CASE", "REVERSE", "TRIM"}
_FIG = {"ZERO": "rt.ZERO", "SPACE": "rt.SPACE", "HIGH-VALUE": "rt.HIGH",
        "LOW-VALUE": "rt.LOW", "QUOTE": "rt.QUOTE"}


def _pyname(name):
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not s or s[0].isdigit():
        s = "V_" + s
    return s


def _edit_pic(item):
    return item.pic_expanded or item.pic or ""


def _rt_field(item, buf):
    """Runtime Field for an IR item (used at generation time for the initial image)."""
    cat = _CAT[item.category]
    pic = None
    if cat in "EZ":
        pic = _edit_pic(item)
    elif cat == "N" and item.blank_when_zero:
        cat = "E"
        pic = _edit_pic(item)
    return rt.Field(buf, item.offset, item.length, cat, item.digits, item.scale, item.signed,
                    _USAGE.get(item.usage, "D"), item.sign_leading, item.sign_separate,
                    pic, item.justified_right, item.blank_when_zero)


class _Gen(object):
    def __init__(self, program, module_name, source_lines):
        self.p = program
        self.items = program.items
        self.module_name = module_name
        self.src = source_lines
        self.out = []
        self.consts = {}        # python expr text -> constant name
        self.const_lines = []
        self.ntmp = 0
        self.names = {}
        self.files = {f.name: f for f in program.files}
        self.cur_section_last = None
        self.has_pow = False
        self._name_items()
        self._collect_paragraphs()

    # ------------------------------------------------------------------ names
    def _name_items(self):
        count = {}
        for it in self.items:
            if not it.is_filler:
                count[it.name] = count.get(it.name, 0) + 1
        for it in self.items:
            if it.is_filler:
                self.names[it.id] = "FILLER_%d" % it.id
            elif count[it.name] > 1:
                self.names[it.id] = "%s_%d" % (_pyname(it.name), it.id)
            else:
                self.names[it.id] = _pyname(it.name)
        self.index_names = {}
        for it in self.items:
            for ix in it.indexes:
                self.index_names[ix] = "ix_" + _pyname(ix)

    def _collect_paragraphs(self):
        self.units = []          # (py name, label, Paragraph|None, section name)
        self.para_index = {}     # (section, name) -> index
        self.para_by_name = {}   # name -> [index]
        self.section_range = {}  # section name -> (first, last)
        used = set()
        for sec in self.p.sections:
            first = len(self.units)
            paras = list(sec.paragraphs)
            if not paras:
                paras = [None]
            for k, par in enumerate(paras):
                if par is not None and par.name:
                    label = par.name
                    base = "p_" + _pyname(par.name).lower()
                elif sec.name:
                    label = "(start of section %s)" % sec.name
                    base = "s_" + _pyname(sec.name).lower()
                else:
                    label = "(start of program)"
                    base = "p_main"
                name = base
                n = 1
                while name in used:
                    n += 1
                    name = "%s_%d" % (base, n)
                used.add(name)
                idx = len(self.units)
                self.units.append((name, label, par, sec.name))
                if par is not None and par.name:
                    self.para_index.setdefault((sec.name, par.name), idx)
                    self.para_by_name.setdefault(par.name, []).append(idx)
            if sec.name:
                self.section_range[sec.name] = (first, len(self.units) - 1)

    # ------------------------------------------------------------------ helpers
    def unsupported(self, what, line=0):
        raise UnsupportedFeature(what, line)

    def tmp(self, prefix="_t"):
        self.ntmp += 1
        return "%s%d" % (prefix, self.ntmp)

    def w(self, ind, text):
        self.out.append(("    " * ind + text) if text else "")

    def comment(self, ind, node):
        line = getattr(node, "line", 0)
        text = ""
        if self.src and 0 < line <= len(self.src):
            text = self.src[line - 1][7:72].strip()
        if not text:
            text = node.kind
        self.w(ind, "# line %d: %s" % (line, text))

    def const(self, expr, hint):
        name = self.consts.get(expr)
        if name is None:
            base = re.sub(r"[^A-Za-z0-9]+", "_", hint).strip("_")[:24] or "X"
            name = base
            n = 1
            taken = set(self.consts.values())
            while name in taken:
                n += 1
                name = "%s_%d" % (base, n)
            self.consts[expr] = name
            self.const_lines.append("%s = %s" % (name, expr))
        return name

    def numlit(self, n):
        hint = "K_" + n.value.replace("-", "M").replace("+", "P").replace(".", "_")
        return self.const("rt.numlit(%r)" % n.value, hint)

    def strlit(self, s):
        data = s.value.encode("latin-1")
        hint = "S_" + re.sub(r"[^A-Za-z0-9]+", "_", s.value)[:16]
        return self.const("rt.strlit(%r)" % data, hint)

    def fig(self, f):
        if f.name == "ALL":
            data = (f.literal or " ").encode("latin-1")
            return self.const("rt.all_lit(%r)" % data, "ALL_" + (f.literal or ""))
        return _FIG[f.name]

    def item(self, ref):
        return self.items[ref.item]

    # ------------------------------------------------------------------ typing
    def is_num(self, node):
        if isinstance(node, ir.NumLit):
            return True
        if isinstance(node, ir.Ref):
            it = self.item(node)
            return it.category == "numeric" and node.refmod_start is None and not it.blank_when_zero
        if isinstance(node, (ir.BinOp, ir.UnaryOp, ir.IndexRef)):
            return True
        if isinstance(node, ir.FuncCall):
            return node.name in _NUM_FUNCS
        return False

    def is_int(self, node):
        """Statically integer-valued numeric expression."""
        if isinstance(node, ir.NumLit):
            return node.scale == 0
        if isinstance(node, ir.Ref):
            return self.is_num(node) and self.item(node).scale == 0
        if isinstance(node, ir.IndexRef):
            return True
        if isinstance(node, ir.UnaryOp):
            return self.is_int(node.operand)
        if isinstance(node, ir.BinOp):
            return node.op in "+-*" and self.is_int(node.left) and self.is_int(node.right)
        if isinstance(node, ir.FuncCall):
            return node.name in ("LENGTH", "MOD", "INTEGER", "INTEGER-PART")
        return False

    # ------------------------------------------------------------------ operands
    def ref(self, r, allow_table=False):
        it = self.item(r)
        base = "self." + self.names[it.id]
        if it.is_filler:
            self.unsupported("reference to FILLER", r.line)
        nd = len(it.dims)
        if len(r.subscripts) != nd:
            if allow_table and not r.subscripts:
                pass
            else:
                self.unsupported("subscript count mismatch on %s" % it.name, r.line)
        elif nd:
            const = 0
            parts = []
            for sub, dim in zip(r.subscripts, it.dims):
                if isinstance(sub, ir.NumLit) and sub.scale == 0:
                    const += (int(sub.value) - 1) * dim.stride
                else:
                    parts.append("(%s - 1) * %d" % (self.int_expr(sub), dim.stride)
                                 if dim.stride != 1 else "(%s - 1)" % self.int_expr(sub))
            if const or not parts:
                parts.append(str(const))
            base = "%s.at(%s)" % (base, " + ".join(parts))
        if r.refmod_start is not None:
            if r.refmod_length is not None:
                base = "rt.refmod(%s, %s, %s)" % (base, self.int_expr(r.refmod_start),
                                                  self.int_expr(r.refmod_length))
            else:
                base = "rt.refmod(%s, %s)" % (base, self.int_expr(r.refmod_start))
        return base

    def int_expr(self, node):
        """Python int expression (truncated toward zero)."""
        if isinstance(node, ir.NumLit) and node.scale == 0:
            return str(int(node.value))
        if isinstance(node, ir.IndexRef):
            return "self." + self.index_names[node.name]
        if isinstance(node, ir.Ref) and self.is_num(node):
            return self.ref(node) + ".int()"
        if isinstance(node, ir.BinOp) and node.op in "+-*" and self.is_int(node):
            return "(%s %s %s)" % (self.int_expr(node.left), node.op, self.int_expr(node.right))
        if isinstance(node, ir.UnaryOp) and self.is_int(node):
            return "(-%s)" % self.int_expr(node.operand)
        return "(%s).int()" % self.num(node)

    def num(self, node):
        """Python expression of type rt.Dec."""
        if isinstance(node, ir.NumLit):
            return self.numlit(node) + ".d"
        if isinstance(node, ir.Ref):
            it = self.item(node)
            if not self.is_num(node):
                if it.category == "numeric-edited" and node.refmod_start is None:
                    return self.ref(node) + ".dec()"
                self.unsupported("non-numeric item %s in arithmetic" % it.name, node.line)
            return self.ref(node) + ".dec()"
        if isinstance(node, ir.IndexRef):
            return "rt.dint(self.%s)" % self.index_names[node.name]
        if isinstance(node, ir.Figurative):
            if node.name == "ZERO":
                return "rt.D0"
            self.unsupported("figurative %s in arithmetic" % node.name)
        if isinstance(node, ir.UnaryOp):
            return "(-%s)" % self.num(node.operand)
        if isinstance(node, ir.BinOp):
            if node.op == "**":
                if not self.is_int(node.right):
                    self.unsupported("exponentiation with a non-integer exponent")
                if self._const_negative(node.right):
                    # cob_decimal_pow overwrites its exponent operand; for a negative
                    # literal that is cobc's shared literal constant, so every later use
                    # of that literal in the program computes with a corrupted value
                    self.unsupported("exponentiation with a negative literal exponent "
                                     "(cobc 3.1.2 corrupts its literal pool; not reproducible)")
                self.has_pow = True
                return "(%s ** %s)" % (self.num(node.left), self.num(node.right))
            return "(%s %s %s)" % (self.num(node.left), node.op, self.num(node.right))
        if isinstance(node, ir.FuncCall):
            return self.num_func(node)
        self.unsupported("%s in arithmetic expression" % node.kind, getattr(node, "line", 0))

    def _const_negative(self, node):
        """True if the expression is built from literals only and is negative."""
        for n in [node] + list(ir.walk(node)):
            if isinstance(n, (ir.Ref, ir.IndexRef, ir.FuncCall)):
                return False
        try:
            return eval(self._const_py(node)) < 0
        except Exception:
            return True

    def _const_py(self, node):
        if isinstance(node, ir.NumLit):
            return "(%d)" % int(node.value)
        if isinstance(node, ir.UnaryOp):
            return "(-%s)" % self._const_py(node.operand)
        if isinstance(node, ir.BinOp) and node.op in "+-*":
            return "(%s %s %s)" % (self._const_py(node.left), node.op, self._const_py(node.right))
        raise ValueError(node.kind)

    def num_func(self, f):
        n = f.name
        if n == "LENGTH":
            a = f.args[0]
            if isinstance(a, ir.Ref):
                it = self.item(a)
                if a.refmod_start is not None:
                    return "rt.dint(%s.len)" % self.ref(a)
                return "rt.dint(%d)" % it.length
            if isinstance(a, ir.StrLit):
                return "rt.dint(%d)" % len(a.value)
            if isinstance(a, ir.NumLit):
                return "rt.dint(%d)" % a.digits
            if isinstance(a, ir.FuncCall) and a.name in _STR_FUNCS:
                return "rt.dint(%s.len)" % self.operand(a)
            self.unsupported("FUNCTION LENGTH argument", f.line)
        if n == "NUMVAL":
            return "rt.fn_numval(%s)" % self.operand(f.args[0])
        if n in _NUM_FUNCS:
            fn = {"MOD": "fn_mod", "REM": "fn_rem", "INTEGER": "fn_integer",
                  "INTEGER-PART": "fn_integer_part", "ABS": "fn_abs", "MAX": "fn_max",
                  "MIN": "fn_min"}[n]
            for a in f.args:
                if not self.is_num(a):
                    self.unsupported("FUNCTION %s with a non-numeric argument" % n, f.line)
            return "rt.%s(%s)" % (fn, ", ".join(self.num(a) for a in f.args))
        self.unsupported("FUNCTION %s in arithmetic" % n, f.line)

    def operand(self, node, line=0):
        """Python expression of a field-like operand (Field / Fig)."""
        if isinstance(node, ir.Ref):
            return self.ref(node)
        if isinstance(node, ir.NumLit):
            return self.numlit(node)
        if isinstance(node, ir.StrLit):
            return self.strlit(node)
        if isinstance(node, ir.Figurative):
            return self.fig(node)
        if isinstance(node, ir.IndexRef):
            return "rt.intfield(self.%s)" % self.index_names[node.name]
        if isinstance(node, ir.FuncCall):
            if node.name in ("UPPER-CASE", "LOWER-CASE", "REVERSE"):
                fn = {"UPPER-CASE": "fn_upper", "LOWER-CASE": "fn_lower", "REVERSE": "fn_reverse"}[node.name]
                return "rt.%s(%s)" % (fn, self.str_arg(node.args[0], node))
            if node.name == "TRIM":
                a = self.str_arg(node.args[0], node)
                if len(node.args) > 1:
                    return "rt.fn_trim(%s, %r)" % (a, node.args[1].value)
                return "rt.fn_trim(%s)" % a
            self.unsupported("FUNCTION %s used as a data operand (its display format is "
                             "specific to cobc's temporary fields)" % node.name, node.line or line)
        self.unsupported("%s as operand" % node.kind, line)

    def str_arg(self, a, f):
        if isinstance(a, ir.Ref):
            it = self.item(a)
            if it.category == "numeric" and it.usage != "DISPLAY":
                self.unsupported("FUNCTION %s on a non-DISPLAY numeric item" % f.name, f.line)
            return self.ref(a)
        if isinstance(a, (ir.StrLit, ir.FuncCall)):
            return self.operand(a, f.line)
        self.unsupported("FUNCTION %s argument" % f.name, f.line)

    # ------------------------------------------------------------------ conditions
    def relation(self, op, left, right, line=0):
        pyop = _PYOP[op]
        lz = isinstance(left, ir.Figurative)
        rz = isinstance(right, ir.Figurative)
        ln = self.is_num(left)
        rn = self.is_num(right)
        if lz and left.name == "ZERO" and rn:
            return "rt.dcmp(rt.D0, %s) %s 0" % (self.num(right), pyop)
        if rz and right.name == "ZERO" and ln:
            right = ir.NumLit("0", 1, 0, False)
            rz = False
            rn = True
        if ln and rn:
            if isinstance(left, ir.Ref) and isinstance(right, ir.Ref) and self._same_udisp(left, right):
                # two unsigned DISPLAY items of the same picture: cobc compares the bytes
                return "rt.cmp_raw(%s, %s) %s 0" % (self.ref(left), self.ref(right), pyop)
            if (isinstance(left, ir.Ref) and self._numdisp_ok(left)
                    and self._fits_ll(right)):
                return "rt.cmp_numdisp(%s, %s) %s 0" % (self.ref(left), self.int_expr(right), pyop)
            if self._fits_ll(right) and isinstance(right, ir.Ref):
                # cobc reads an integer item on the right with cob_get_llint
                return "rt.dcmp(%s, rt.dint(%s)) %s 0" % (self.num(left), self.int_expr(right), pyop)
            return "rt.dcmp(%s, %s) %s 0" % (self.num(left), self.num(right), pyop)
        for x in (left, right):
            if isinstance(x, (ir.BinOp, ir.UnaryOp, ir.IndexRef)) or (
                    isinstance(x, ir.FuncCall) and x.name in _NUM_FUNCS):
                self.unsupported("comparison of an arithmetic expression with a non-numeric operand", line)
            if isinstance(x, ir.Ref):
                it = self.item(x)
                if it.category == "numeric" and it.scale > 0 and x.refmod_start is None:
                    self.unsupported("comparison of a non-integer numeric item with a "
                                     "non-numeric operand", line)
        return "rt.acmp(%s, %s) %s 0" % (self.operand(left, line), self.operand(right, line), pyop)

    def _same_udisp(self, a, b):
        x, y = self.item(a), self.item(b)
        for it, r in ((x, a), (y, b)):
            if not (it.category == "numeric" and it.usage == "DISPLAY" and not it.signed
                    and r.refmod_start is None and not it.blank_when_zero):
                return False
        return x.digits == y.digits and x.scale == y.scale

    def _numdisp_ok(self, r):
        it = self.item(r)
        return (it.category == "numeric" and it.usage == "DISPLAY" and it.scale == 0
                and not it.sign_leading and not it.sign_separate and r.refmod_start is None
                and not it.blank_when_zero)

    def _fits_ll(self, node):
        if isinstance(node, ir.NumLit):
            return node.scale == 0 and node.digits <= 18
        if isinstance(node, ir.Ref):
            it = self.item(node)
            return self.is_num(node) and it.scale == 0 and it.digits <= 18
        return False

    def cond(self, c):
        if isinstance(c, ir.Relation):
            return self.relation(c.op, c.left, c.right)
        if isinstance(c, ir.And):
            return "(" + " and ".join(self.cond(x) for x in c.operands) + ")"
        if isinstance(c, ir.Or):
            return "(" + " or ".join(self.cond(x) for x in c.operands) + ")"
        if isinstance(c, ir.Not):
            return "(not %s)" % self.cond(c.operand)
        if isinstance(c, ir.ClassCond):
            fn = {"NUMERIC": "is_numeric", "ALPHABETIC": "is_alphabetic",
                  "ALPHABETIC-LOWER": "is_alphabetic_lower",
                  "ALPHABETIC-UPPER": "is_alphabetic_upper"}[c.cls]
            if not isinstance(c.operand, (ir.Ref, ir.StrLit, ir.Figurative)):
                self.unsupported("class condition on %s" % c.operand.kind)
            if isinstance(c.operand, ir.Ref) and c.cls != "NUMERIC":
                it = self.item(c.operand)
                if it.category == "numeric" and it.usage != "DISPLAY":
                    self.unsupported("ALPHABETIC test on a non-DISPLAY numeric item")
            s = "rt.%s(%s)" % (fn, self.operand(c.operand))
            return "(not %s)" % s if c.negated else s
        if isinstance(c, ir.SignCond):
            # cobc compiles sign conditions as comparisons with 0
            op = {"POSITIVE": ">", "NEGATIVE": "<", "ZERO": "="}[c.sign]
            if not self.is_num(c.operand):
                self.unsupported("sign condition on a non-numeric operand")
            s = self.relation(op, c.operand, ir.NumLit("0", 1, 0, False))
            return "(not %s)" % s if c.negated else "(%s)" % s
        if isinstance(c, ir.CondNameRef):
            return self.condname(c)
        self.unsupported("condition %s" % c.kind)

    def condname(self, c):
        it = self.items[c.item]
        cn = it.conditions[c.index]
        subject = ir.Ref(item=c.item, name=it.name, subscripts=list(c.subscripts), line=c.line)
        parts = []
        for vr in cn.values:
            if vr.high is None:
                parts.append(self.relation("=", subject, vr.low, c.line))
            else:
                parts.append("(%s and %s)" % (self.relation(">=", subject, vr.low, c.line),
                                              self.relation("<=", subject, vr.high, c.line)))
        if len(parts) == 1:
            return "(%s)" % parts[0]
        return "(" + " or ".join(parts) + ")"

    # ------------------------------------------------------------------ statements
    def block(self, stmts, ind):
        if not stmts:
            self.w(ind, "pass")
            return
        for s in stmts:
            self.stmt(s, ind)

    def stmt(self, s, ind):
        self.comment(ind, s)
        m = getattr(self, "s_" + s.kind, None)
        if m is None:
            self.unsupported("statement %s" % s.kind, getattr(s, "line", 0))
        m(s, ind)

    def target_field(self, t, line, giving=True):
        it = self.item(t)
        if t.refmod_start is not None:
            self.unsupported("reference-modified arithmetic target", line)
        if it.category == "numeric" or (it.category == "numeric-edited" and giving):
            return self.ref(t)
        self.unsupported("arithmetic target %s is not numeric" % it.name, line)

    def _stores(self, s, ind, targets, value_of, pre=None):
        """Emit the stores of an arithmetic statement + SIZE ERROR handling."""
        keep = s.on_size_error is not None or s.not_on_size_error is not None
        first = True
        if pre is not None:
            self.w(ind, "_se = %s" % pre)
            first = False
        for t in targets:
            giving = getattr(s, "giving", True) or isinstance(s, ir.Compute)
            f = self.target_field(t.ref, s.line, giving)
            args = "%s, %s" % (f, value_of(f))
            if t.rounded or keep:
                args += ", %s" % ("True" if t.rounded else "False")
            if keep:
                args += ", True"
                if first:
                    self.w(ind, "_se = rt.store(%s)" % args)
                else:
                    self.w(ind, "_se = rt.store(%s) or _se" % args)
            else:
                self.w(ind, "rt.store(%s)" % args)
            first = False
        self._handlers(s, ind, keep)

    def _handlers(self, s, ind, keep, var="_se", on="on_size_error", not_on="not_on_size_error"):
        a = getattr(s, on)
        b = getattr(s, not_on)
        if not keep:
            return
        if a is not None:
            self.w(ind, "if %s:" % var)
            self.block(a, ind + 1)
            if b is not None:
                self.w(ind, "else:")
                self.block(b, ind + 1)
        elif b is not None:
            self.w(ind, "if not %s:" % var)
            self.block(b, ind + 1)

    def _sum(self, operands):
        return " + ".join(self.num(o) for o in operands)

    def s_Add(self, s, ind):
        total = self._sum(s.operands)
        if len(s.targets) > 1 or len(s.operands) > 1:
            self.w(ind, "_v = %s" % total)
            total = "_v"
        if s.giving:
            self._stores(s, ind, s.targets, lambda f: total)
        else:
            self._stores(s, ind, s.targets, lambda f: "%s.dec() + %s" % (f, total))

    def s_Subtract(self, s, ind):
        total = self._sum(s.operands)
        if s.giving:
            self.w(ind, "_v = %s - (%s)" % (self.num(s.minuend), total))
            self._stores(s, ind, s.targets, lambda f: "_v")
        else:
            if len(s.targets) > 1 or len(s.operands) > 1:
                self.w(ind, "_v = %s" % total)
                total = "_v"
            self._stores(s, ind, s.targets, lambda f: "%s.dec() - %s" % (f, total))

    def s_Multiply(self, s, ind):
        if s.giving:
            self.w(ind, "_v = %s * %s" % (self.num(s.left), self.num(s.right)))
            self._stores(s, ind, s.targets, lambda f: "_v")
        else:
            left = self.num(s.left)
            self._stores(s, ind, s.targets, lambda f: "%s.dec() * %s" % (f, left))

    def s_Divide(self, s, ind):
        keep = s.on_size_error is not None or s.not_on_size_error is not None
        if s.remainder is not None:
            if len(s.targets) != 1:
                self.unsupported("DIVIDE ... REMAINDER with several targets", s.line)
            t = s.targets[0]
            q = self.target_field(t.ref, s.line)
            r = self.target_field(s.remainder, s.line)
            call = "rt.divide_rem(%s, %s, %s, %s, %s, %s)" % (
                self.num(s.dividend), self.num(s.divisor), q, r,
                "True" if t.rounded else "False", "True" if keep else "False")
            self.w(ind, ("_se = " if keep else "") + call)
            self._handlers(s, ind, keep)
            return
        if s.giving:
            self.w(ind, "_v = %s / %s" % (self.num(s.dividend), self.num(s.divisor)))
            self._stores(s, ind, s.targets, lambda f: "_v")
        else:
            d = self.num(s.divisor)
            if len(s.targets) > 1:
                self.w(ind, "_v = %s" % d)
                d = "_v"
            self._stores(s, ind, s.targets, lambda f: "%s.dec() / %s" % (f, d))

    def s_Compute(self, s, ind):
        self.has_pow = False
        v = self.num(s.expr)
        keep = s.on_size_error is not None or s.not_on_size_error is not None
        if self.has_pow and keep:
            # 0 ** 0 yields 1 *and* raises the size error condition
            self.w(ind, "rt.EXC[0] = False")
            self.w(ind, "_v = %s" % v)
            self._stores(s, ind, s.targets, lambda f: "_v", pre="rt.EXC[0]")
        else:
            self.w(ind, "_v = %s" % v)
            self._stores(s, ind, s.targets, lambda f: "_v")

    # ---- MOVE family
    def _check_move(self, src, t, line):
        it = self.item(t)
        cat = it.category if t.refmod_start is None else "alphanumeric"
        if isinstance(src, ir.Figurative):
            if src.name == "SPACE" and cat in ("numeric", "numeric-edited"):
                self.unsupported("MOVE SPACE to a numeric item (rejected by cobc)", line)
            if src.name != "ZERO" and cat == "numeric" and it.usage != "DISPLAY":
                self.unsupported("MOVE %s to a COMP/COMP-3 item" % src.name, line)
        if isinstance(src, ir.Ref):
            si = self.item(src)
            if (si.category == "numeric" and si.scale > 0 and src.refmod_start is None
                    and cat in ("alphanumeric", "alphabetic", "alphanumeric-edited")):
                self.unsupported("MOVE of a non-integer numeric item to an alphanumeric item "
                                 "(rejected by cobc)", line)
        if (isinstance(src, ir.StrLit) and cat in ("numeric", "numeric-edited")
                and not (src.value.isdigit() and src.value.isascii())):
            # cobc compiles this MOVE at compile time with rules of its own
            self.unsupported("MOVE of a non-digit alphanumeric literal to a numeric item", line)
        if isinstance(src, ir.NumLit) and src.scale > 0 and cat in (
                "alphanumeric", "alphabetic", "alphanumeric-edited", "group"):
            self.unsupported("MOVE of a non-integer literal to an alphanumeric item", line)

    def s_Move(self, s, ind):
        src = s.source
        if isinstance(src, ir.FuncCall) and src.name in _NUM_FUNCS:
            v = self.num(src)
            for t in s.targets:
                it = self.item(t)
                if it.category not in ("numeric", "numeric-edited") or t.refmod_start is not None:
                    self.unsupported("MOVE of numeric FUNCTION %s to a non-numeric item" % src.name, s.line)
                self.w(ind, "rt.store(%s, %s)" % (self.ref(t), v))
            return
        for t in s.targets:
            self._check_move(src, t, s.line)
            self.w(ind, "rt.move(%s, %s)" % (self.operand(src, s.line), self.ref(t)))

    def s_SetCondition(self, s, ind):
        for c in s.conditions:
            it = self.items[c.item]
            cn = it.conditions[c.index]
            val = cn.values[0].low
            t = ir.Ref(item=c.item, name=it.name, subscripts=list(c.subscripts), line=s.line)
            self._check_move(val, t, s.line)
            self.w(ind, "rt.move(%s, %s)" % (self.operand(val, s.line), self.ref(t)))

    def s_SetIndex(self, s, ind):
        for t in s.targets:
            v = self.int_expr(s.value)
            if isinstance(t, ir.IndexRef):
                name = "self." + self.index_names[t.name]
                if s.op == "TO":
                    self.w(ind, "%s = %s" % (name, v))
                elif s.op == "UP":
                    self.w(ind, "%s += %s" % (name, v))
                else:
                    self.w(ind, "%s -= %s" % (name, v))
            else:
                f = self.target_field(t, s.line)
                if s.op == "TO":
                    self.w(ind, "rt.store(%s, rt.dint(%s))" % (f, v))
                elif s.op == "UP":
                    self.w(ind, "rt.store(%s, %s.dec() + rt.dint(%s))" % (f, f, v))
                else:
                    self.w(ind, "rt.store(%s, %s.dec() - rt.dint(%s))" % (f, f, v))

    def _init_plan(self, it, base_dims, extra, out):
        if it.is_filler or it.redefines is not None:
            return
        self._init_plan_any(it, base_dims, extra, out)

    def _init_plan_any(self, it, base_dims, extra, out):
        if it.category == "group":
            for cid in it.children:
                ch = self.items[cid]
                self._init_plan(ch, base_dims, extra, out)
            return
        dims = it.dims[base_dims:]
        rel = it.offset
        out.append((it, rel, [(d.count, d.stride) for d in dims]))

    def s_Initialize(self, s, ind):
        for t in s.targets:
            it = self.item(t)
            if t.refmod_start is not None:
                self.unsupported("INITIALIZE with reference modification", s.line)
            if len(t.subscripts) != len(it.dims):
                self.unsupported("INITIALIZE of a table without subscripts", s.line)
            plan = []
            self._init_plan_any(it, len(it.dims), 0, plan)
            # delta of the (subscripted) target relative to its first occurrence
            if it.dims:
                parts = ["(%s - 1) * %d" % (self.int_expr(sub), d.stride)
                         for sub, d in zip(t.subscripts, it.dims)]
                delta = " + ".join(parts)
            else:
                delta = "0"
            if len(plan) == 1 and not plan[0][2]:
                self.w(ind, "rt.init_item(%s)" % self.ref(t))
                continue
            self.w(ind, "_d = %s" % delta)
            for ch, rel, dims in plan:
                name = "self." + self.names[ch.id]
                if not dims:
                    self.w(ind, "rt.init_item(%s.at(_d))" % name)
                elif len(dims) == 1:
                    self.w(ind, "for _i in range(%d):" % dims[0][0])
                    self.w(ind + 1, "rt.init_item(%s.at(_d + _i * %d))" % (name, dims[0][1]))
                else:
                    self.w(ind, "for _i in range(%d):" % dims[0][0])
                    self.w(ind + 1, "for _j in range(%d):" % dims[1][0])
                    self.w(ind + 2, "rt.init_item(%s.at(_d + _i * %d + _j * %d))"
                           % (name, dims[0][1], dims[1][1]))

    # ---- control flow
    def s_If(self, s, ind):
        self.w(ind, "if %s:" % self.cond(s.cond))
        self.block(s.then, ind + 1)
        if s.else_ is not None:
            self.w(ind, "else:")
            self.block(s.else_, ind + 1)

    def _when_match(self, subj, obj, line):
        if obj.mode == "any":
            return "True"
        if subj.mode == "expr":
            if obj.mode != "value":
                self.unsupported("EVALUATE object %s for an expression subject" % obj.mode, line)
            if obj.high is None:
                c = self.relation("=", subj.value, obj.value, line)
            else:
                c = "(%s and %s)" % (self.relation(">=", subj.value, obj.value, line),
                                     self.relation("<=", subj.value, obj.high, line))
            return "(not (%s))" % c if obj.negated else "(%s)" % c
        if subj.mode == "cond":
            sc = self.cond(subj.value)
        else:
            sc = "True" if subj.mode == "true" else "False"
        if obj.mode == "true":
            oc = "True"
        elif obj.mode == "false":
            oc = "False"
        elif obj.mode == "cond":
            oc = self.cond(obj.value)
        else:
            self.unsupported("EVALUATE value object for a TRUE/FALSE subject", line)
        if sc == "True":
            return oc
        if sc == "False":
            return "(not %s)" % oc
        return "(bool(%s) == bool(%s))" % (sc, oc)

    def s_Evaluate(self, s, ind):
        kw = "if"
        if not s.whens:
            if s.other:
                self.block(s.other, ind)
            else:
                self.w(ind, "pass")
            return
        for wc in s.whens:
            alts = []
            for alt in wc.alternatives:
                if len(alt) != len(s.subjects):
                    self.unsupported("EVALUATE WHEN with a wrong number of objects", wc.line)
                ms = [self._when_match(sj, ob, wc.line) for sj, ob in zip(s.subjects, alt)]
                ms = [m for m in ms if m != "True"] or ["True"]
                alts.append(" and ".join(ms) if len(ms) > 1 else ms[0])
            if len(alts) > 1:
                c = " or ".join("(%s)" % a for a in alts)
            else:
                c = alts[0]
            self.w(ind, "%s %s:" % (kw, c))
            self.block(wc.body, ind + 1)
            kw = "elif"
        if s.other is not None:
            self.w(ind, "else:")
            self.block(s.other, ind + 1)

    def proc_range(self, target, thru, line):
        first, last = self._proc(target, line)
        if thru is not None:
            last = self._proc(thru, line)[1]
        return first, last

    def _proc(self, pr, line):
        if pr.is_section:
            if pr.name not in self.section_range:
                self.unsupported("unknown section %s" % pr.name, line)
            return self.section_range[pr.name]
        idx = self.para_index.get((pr.section, pr.name))
        if idx is None:
            cands = self.para_by_name.get(pr.name, [])
            if len(cands) != 1:
                self.unsupported("cannot resolve procedure name %s" % pr.name, line)
            idx = cands[0]
        return idx, idx

    def _set_var(self, var, value, ind, line):
        if isinstance(var, ir.IndexRef):
            self.w(ind, "self.%s = %s" % (self.index_names[var.name], self.int_expr(value)))
        else:
            if isinstance(value, ir.IndexRef):
                self.w(ind, "rt.store(%s, rt.dint(self.%s))" % (self.target_field(var, line),
                                                               self.index_names[value.name]))
            elif isinstance(value, (ir.NumLit, ir.Ref)):
                self._check_move(value, var, line)
                self.w(ind, "rt.move(%s, %s)" % (self.operand(value, line), self.ref(var)))
            else:
                self.w(ind, "rt.store(%s, %s)" % (self.target_field(var, line), self.num(value)))

    def _step_var(self, var, step, ind, line):
        if isinstance(var, ir.IndexRef):
            self.w(ind, "self.%s += %s" % (self.index_names[var.name], self.int_expr(step)))
        else:
            f = self.target_field(var, line)
            self.w(ind, "rt.store(%s, %s.dec() + %s)" % (f, f, self.num(step)))

    def s_Perform(self, s, ind):
        if s.target is not None:
            first, last = self.proc_range(s.target, s.thru, s.line)
            name = self.units[first][1]
            if last != first:
                name += " THRU " + self.units[last][1]

            def body(i):
                self.w(i, "self._perform(%d, %d)  # %s" % (first, last, name))
        else:
            def body(i):
                self.loop_depth += 1
                self.block(s.body, i)
                self.loop_depth -= 1
        if s.times is not None:
            v = self.tmp("_n")
            self.w(ind, "%s = %s" % (v, self.int_expr(s.times)))
            self.w(ind, "while %s > 0:" % v)
            self.w(ind + 1, "%s -= 1" % v)
            body(ind + 1)
            return
        if s.varying:
            self._varying(s, ind, body)
            return
        if s.until is not None:
            if s.test_after:
                flag = self.tmp("_first")
                self.w(ind, "%s = True" % flag)
                self.w(ind, "while True:")
                self.w(ind + 1, "if not %s and %s:" % (flag, self.cond(s.until)))
                self.w(ind + 2, "break")
                self.w(ind + 1, "%s = False" % flag)
                body(ind + 1)
            else:
                self.w(ind, "while not %s:" % self.cond(s.until))
                body(ind + 1)
            return
        if s.target is not None:
            body(ind)
        else:
            # plain inline PERFORM: runs once (EXIT PERFORM [CYCLE] leaves it)
            self.w(ind, "for _once in (0,):")
            body(ind + 1)

    def _varying(self, s, ind, body):
        vs = s.varying
        n = len(vs)
        for v in vs:
            self._set_var(v.var, v.start, ind, s.line)
        flag = self.tmp("_first")
        self.w(ind, "%s = True" % flag)
        self.w(ind, "while True:")
        i1 = ind + 1
        if not s.test_after:
            # step the innermost variable (not before the first pass), then test
            # the conditions from the outermost one inwards (order observed with cobc)
            self.w(i1, "if not %s:" % flag)
            self._step_var(vs[-1].var, vs[-1].step, i1 + 1, s.line)
            self.w(i1, "%s = False" % flag)
            self.w(i1, "if %s:" % self.cond(vs[0].until))
            self.w(i1 + 1, "break")
            for k in range(1, n):
                # inner loop k exhausted: step the next outer variable, restart this one
                self.w(i1, "if %s:" % self.cond(vs[k].until))
                self._step_var(vs[k - 1].var, vs[k - 1].step, i1 + 1, s.line)
                self._set_var(vs[k].var, vs[k].start, i1 + 1, s.line)
                self.w(i1 + 1, "%s = True" % flag)
                self.w(i1 + 1, "continue")
            body(i1)
        else:
            if n != 1:
                self.unsupported("PERFORM WITH TEST AFTER VARYING ... AFTER", s.line)
            self.w(i1, "if not %s:" % flag)
            self.w(i1 + 1, "if %s:" % self.cond(vs[0].until))
            self.w(i1 + 2, "break")
            self._step_var(vs[0].var, vs[0].step, i1 + 1, s.line)
            self.w(i1, "%s = False" % flag)
            body(i1)

    def s_GoTo(self, s, ind):
        first, _ = self._proc(s.target, s.line)
        self.w(ind, "return %d  # GO TO %s" % (first, self.units[first][1]))

    def s_Exit(self, s, ind):
        if s.what in ("EXIT", "PROGRAM"):
            self.w(ind, "pass")
        elif s.what == "PARAGRAPH":
            self.w(ind, "return None")
        elif s.what == "SECTION":
            if self.cur_section_last is None:
                self.unsupported("EXIT SECTION outside a section", s.line)
            self.w(ind, "return %d  # end of section" % (-(self.cur_section_last + 1)))
        elif s.what == "PERFORM":
            if not self.loop_depth:
                self.unsupported("EXIT PERFORM outside an inline PERFORM", s.line)
            self.w(ind, "break")
        elif s.what == "PERFORM CYCLE":
            if not self.loop_depth:
                self.unsupported("EXIT PERFORM CYCLE outside an inline PERFORM", s.line)
            self.w(ind, "continue")
        else:
            self.unsupported("EXIT %s" % s.what, s.line)

    def s_Continue(self, s, ind):
        self.w(ind, "pass")

    def s_NextSentence(self, s, ind):
        self.w(ind, "raise rt.NextSentence()")

    def s_StopRun(self, s, ind):
        if s.returning is None:
            self.w(ind, "raise rt.StopRun()")
        else:
            self.w(ind, "raise rt.StopRun(%s)" % self.int_expr(s.returning))

    # ---- I/O
    def s_Display(self, s, ind):
        items = []
        for x in s.items:
            if isinstance(x, ir.FuncCall) and x.name in _NUM_FUNCS:
                self.unsupported("DISPLAY of numeric FUNCTION %s" % x.name, s.line)
            items.append(self.operand(x, s.line))
        args = "[%s]" % ", ".join(items)
        if s.no_advancing:
            args += ", no_advancing=True"
        if s.upon == "STDERR":
            args += ", stderr=True"
        elif s.upon != "STDOUT":
            self.unsupported("DISPLAY UPON %s" % s.upon, s.line)
        self.w(ind, "self.rt.display(%s)" % args)

    def s_Accept(self, s, ind):
        self.w(ind, "self.rt.accept(%s)" % self.ref(s.target))

    def _raw_operand(self, x, line, what):
        if isinstance(x, ir.FuncCall) and x.name in _NUM_FUNCS:
            self.unsupported("numeric FUNCTION in %s" % what, line)
        if isinstance(x, ir.IndexRef):
            self.unsupported("index-name in %s" % what, line)
        return self.operand(x, line)

    def s_StringStmt(self, s, ind):
        srcs = []
        for src in s.sources:
            d = "None" if src.delimiter is None else self._raw_operand(src.delimiter, s.line, "STRING")
            srcs.append("(%s, %s)" % (self._raw_operand(src.value, s.line, "STRING"), d))
        ptr = "None" if s.pointer is None else self.ref(s.pointer)
        keep = s.on_overflow is not None or s.not_on_overflow is not None
        call = "rt.string_stmt([%s], %s, %s)" % (", ".join(srcs), self.ref(s.into), ptr)
        self.w(ind, ("_ov = " if keep else "") + call)
        self._handlers(s, ind, keep, "_ov", "on_overflow", "not_on_overflow")

    def s_Unstring(self, s, ind):
        dl = ["(%s, %s)" % (self._raw_operand(d.value, s.line, "UNSTRING"), bool(d.all))
              for d in s.delimiters]
        intos = []
        for i in s.intos:
            intos.append("(%s, %s, %s)" % (
                self.ref(i.target),
                "None" if i.delimiter_in is None else self.ref(i.delimiter_in),
                "None" if i.count_in is None else self.ref(i.count_in)))
        ptr = "None" if s.pointer is None else self.ref(s.pointer)
        tal = "None" if s.tallying is None else self.ref(s.tallying)
        keep = s.on_overflow is not None or s.not_on_overflow is not None
        call = "rt.unstring(%s, [%s], [%s], %s, %s)" % (
            self.ref(s.source), ", ".join(dl), ", ".join(intos), ptr, tal)
        self.w(ind, ("_ov = " if keep else "") + call)
        self._handlers(s, ind, keep, "_ov", "on_overflow", "not_on_overflow")

    def _bound(self, b, line):
        if b is None:
            return "None, None"
        if b.before is not None and b.after is not None:
            # cobc applies the two phrases in source order (the second one searches
            # inside the region left by the first); the IR does not keep that order
            self.unsupported("INSPECT with both BEFORE and AFTER on one phrase", line)
        return "%s, %s" % (
            "None" if b.before is None else self._raw_operand(b.before, line, "INSPECT"),
            "None" if b.after is None else self._raw_operand(b.after, line, "INSPECT"))

    def s_Inspect(self, s, ind):
        it = self.item(s.target)
        if it.category == "numeric" and it.usage != "DISPLAY" and s.target.refmod_start is None:
            self.unsupported("INSPECT of a non-DISPLAY item", s.line)
        tgt = self.ref(s.target)
        if s.tallying:
            items = []
            for t in s.tallying:
                v = "None" if t.value is None else self._raw_operand(t.value, s.line, "INSPECT")
                items.append("(%s, %r, %s, %s)" % (self.ref(t.counter), t.mode, v,
                                                   self._bound(t.bound, s.line)))
            self.w(ind, "rt.inspect_tally(%s, [%s])" % (tgt, ", ".join(items)))
        if s.replacing:
            items = []
            for r in s.replacing:
                v = "None" if r.value is None else self._raw_operand(r.value, s.line, "INSPECT")
                items.append("(%r, %s, %s, %s)" % (r.mode, v,
                                                   self._raw_operand(r.by, s.line, "INSPECT"),
                                                   self._bound(r.bound, s.line)))
            self.w(ind, "rt.inspect_replace(%s, [%s])" % (tgt, ", ".join(items)))
        if s.converting is not None:
            c = s.converting
            self.w(ind, "rt.inspect_convert(%s, %s, %s, %s)" % (
                tgt, self._raw_operand(c.source, s.line, "INSPECT"),
                self._raw_operand(c.to, s.line, "INSPECT"), self._bound(c.bound, s.line)))

    def _file(self, name, line):
        if name not in self.files:
            self.unsupported("unknown file %s" % name, line)
        return "self.f_" + _pyname(name)

    def s_Open(self, s, ind):
        for spec in s.files:
            self.w(ind, "%s.open(%r)" % (self._file(spec.file, s.line), spec.mode))

    def s_Close(self, s, ind):
        for name in s.files:
            self.w(ind, "%s.close()" % self._file(name, s.line))

    def s_Read(self, s, ind):
        f = self._file(s.file, s.line)
        fd = self.files[s.file]
        self.w(ind, "_st = %s.read(%s)" % (f, "True" if s.at_end is not None else "False"))
        need_ok = s.into is not None or s.not_at_end is not None
        if need_ok:
            self.w(ind, "if _st == 0:")
            if s.into is not None:
                rec = self._file_record(fd)
                self.w(ind + 1, "rt.move(self.%s, %s)" % (self.names[rec.id], self.ref(s.into)))
            if s.not_at_end is not None:
                self.block(s.not_at_end, ind + 1)
        if s.at_end is not None:
            self.w(ind, "%s _st == 1:" % ("elif" if need_ok else "if"))
            self.block(s.at_end, ind + 1)

    def _file_record(self, fd):
        recs = [self.items[i] for i in fd.records]
        best = recs[0]
        for r in recs:
            if r.length > best.length:
                best = r
        return best

    def s_Write(self, s, ind):
        f = self._file(s.file, s.line)
        if s.record.subscripts or s.record.refmod_start is not None:
            self.unsupported("WRITE of a subscripted record", s.line)
        rec = self.ref(s.record)
        if s.from_ is not None:
            self._check_move(s.from_, s.record, s.line)
            self.w(ind, "rt.move(%s, %s)" % (self.operand(s.from_, s.line), rec))
        self.w(ind, "%s.write(%s)" % (f, rec))

    def s_Search(self, s, ind):
        self.unsupported("SEARCH", s.line)

    # ------------------------------------------------------------------ module
    def _contains(self, stmts, cls, stop_at_perform=False):
        for st in stmts:
            for n in ir.walk(st):
                if isinstance(n, cls):
                    return True
            if isinstance(st, cls):
                return True
        return False

    def emit_paragraphs(self):
        for idx, (name, label, par, secname) in enumerate(self.units):
            self.cur_section_last = self.section_range[secname][1] if secname else None
            self.w(1, "")
            self.w(1, "def %s(self):" % name)
            self.w(2, '"""[%d] %s%s"""' % (idx, label, (" (section %s)" % secname) if secname else ""))
            n0 = len(self.out)
            if par is not None:
                for sent in par.sentences:
                    has_ns = any(isinstance(n, ir.NextSentence)
                                 for st in sent.statements for n in [st] + list(ir.walk(st)))
                    if has_ns:
                        self.w(2, "try:")
                        self.block(sent.statements, 3)
                        self.w(2, "except rt.NextSentence:")
                        self.w(3, "pass")
                    else:
                        for st in sent.statements:
                            self.stmt(st, 2)
            self.w(2, "return None")

    def initial_image(self, root):
        """Initial bytes of a WORKING-STORAGE record (computed with the runtime itself)."""
        buf = bytearray(root.storage_length)
        if root.section == "FILE":
            return bytes(buf)      # record areas start as NUL bytes
        if root.section == "SPECIAL":
            return bytes(buf)

        def init(it, delta):
            if it.redefines is not None:
                return
            count = it.occurs or 1
            stride = it.dims[-1].stride if it.occurs else 0
            for i in range(count):
                d = delta + i * stride
                if it.value is not None:
                    rt.set_value(_rt_field(it, buf).at(d), self._value(it.value))
                elif it.category == "group":
                    for cid in it.children:
                        init(self.items[cid], d)
                else:
                    rt.init_item(_rt_field(it, buf).at(d))

        init(root, 0)
        return bytes(buf)

    def _value(self, v):
        if isinstance(v, ir.NumLit):
            return rt.numlit(v.value)
        if isinstance(v, ir.StrLit):
            return rt.strlit(v.value.encode("latin-1"))
        if isinstance(v, ir.Figurative):
            if v.name == "ALL":
                return rt.all_lit((v.literal or " ").encode("latin-1"))
            return {"ZERO": rt.ZERO, "SPACE": rt.SPACE, "HIGH-VALUE": rt.HIGH,
                    "LOW-VALUE": rt.LOW, "QUOTE": rt.QUOTE}[v.name]
        self.unsupported("VALUE %s" % v.kind)

    def field_ctor(self, it):
        cat = _CAT[it.category]
        pic = None
        if cat in "EZ":
            pic = _edit_pic(it)
        elif cat == "N" and it.blank_when_zero:
            cat = "E"
            pic = _edit_pic(it)
        root = self.items[it.record]
        args = ["self.b_%s" % self.names[root.id].lower(), str(it.offset), str(it.length), repr(cat)]
        if cat in "NE":
            args += [str(it.digits), str(it.scale), str(bool(it.signed)), repr(_USAGE.get(it.usage, "D"))]
            if it.sign_leading or it.sign_separate:
                args += ["sl=%s" % bool(it.sign_leading), "ss=%s" % bool(it.sign_separate)]
        if pic is not None:
            args.append("pic=%r" % pic)
        if it.justified_right:
            args.append("just=True")
        if it.blank_when_zero:
            args.append("bwz=True")
        return "rt.Field(%s)" % ", ".join(args)

    def check_items(self):
        for it in self.items:
            if it.category not in _CAT:
                self.unsupported("data category %s" % it.category, it.line)
            if it.category == "numeric" and it.usage not in _USAGE:
                self.unsupported("USAGE %s" % it.usage, it.line)
            if len(it.dims) > 2:
                self.unsupported("more than two table dimensions", it.line)
        for fd in self.p.files:
            if fd.organization != "LINE SEQUENTIAL":
                self.unsupported("file organization %s (only LINE SEQUENTIAL)" % fd.organization, fd.line)
            if fd.assign_item is not None or not fd.assign:
                self.unsupported("ASSIGN TO a data item", fd.line)
            a = fd.assign
            if os.path.isabs(a) or ".." in a.replace("\\", "/").split("/"):
                self.unsupported("file name outside the working directory: %s" % a, fd.line)
            if not fd.records:
                self.unsupported("FD without a record", fd.line)

    def build(self):
        self.check_items()
        self.loop_depth = 0
        self.emit_paragraphs()
        body = self.out
        self.out = []
        p = self.p
        w = self.w
        w(0, "# -*- coding: utf-8 -*-")
        w(0, "# Generated by toride %s (rule-based COBOL -> Python back end)." % TORIDE_VERSION)
        w(0, "# Source file: %s (PROGRAM-ID %s)" % (_safe_text(p.source_name), _safe_text(p.program_id)))
        w(0, "# Behavioural equivalence with the cobc-built original is NOT proven; it holds only")
        w(0, "# as far as it has been verified by differential testing.")
        w(0, "# Do not edit: regenerate from the COBOL source instead.")
        w(0, "import importlib.util as _ilu")
        w(0, "import os")
        w(0, "import sys")
        w(0, "")
        w(0, "_spec = _ilu.spec_from_file_location(")
        w(0, '    "toride_rt", os.path.join(os.path.dirname(os.path.abspath(__file__)), "toride_rt.py"))')
        w(0, "rt = _ilu.module_from_spec(_spec)")
        w(0, "_spec.loader.exec_module(rt)")
        w(0, "")
        head = self.out
        self.out = []
        # ---- class
        w(0, "")
        w(0, "class Program(object):")
        w(1, '"""%s: storage (one bytearray per 01 record) + one method per paragraph."""' % _safe_text(p.program_id))
        w(1, "")
        w(1, "def __init__(self, stdin, stdout, workdir):")
        w(2, "self.rt = rt.Runtime(stdin, stdout, workdir)")
        by_root = {}
        for it in self.items:
            by_root.setdefault(it.record, []).append(it)
        for rid in p.records:
            root = self.items[rid]
            img = self.initial_image(root)
            bname = "self.b_%s" % self.names[rid].lower()
            w(2, "# %02d %s (%s, %d bytes)" % (root.level, root.name, root.section, root.storage_length))
            w(2, "%s = bytearray(%s)" % (bname, _bytes_expr(img)))
            for it in by_root.get(rid, []):
                if it.is_filler:
                    continue
                w(2, "self.%s = %s" % (self.names[it.id], self.field_ctor(it)))
        if self.index_names:
            w(2, "# index-names")
            for ix in sorted(self.index_names):
                w(2, "self.%s = 1" % self.index_names[ix])
        if p.files:
            w(2, "# files")
            for fd in p.files:
                rec = self._file_record(fd)
                st = "None"
                if fd.status is not None:
                    st = self.ref(fd.status)
                w(2, "self.f_%s = rt.LineFile(self.rt, %r, %r, self.%s, %d, %s)" % (
                    _pyname(fd.name), fd.name, fd.assign, self.names[rec.id], fd.record_length, st))
        w(2, "self._paras = [")
        for name, label, par, sec in self.units:
            w(3, "self.%s," % name)
        w(2, "]")
        w(1, "")
        w(1, "def _perform(self, first, last):")
        w(2, '"""Run paragraphs first..last (PERFORM first THRU last).')
        w(2, "")
        w(2, "A paragraph returns None (fall through), an index >= 0 (GO TO) or -(i+1)")
        w(2, "(control reached the end of paragraph i, used by EXIT SECTION).  As in cobc,")
        w(2, "the range is left only when control runs off the end of paragraph ``last``.")
        w(2, '"""')
        w(2, "paras = self._paras")
        w(2, "count = len(paras)")
        w(2, "pc = first")
        w(2, "while pc < count:")
        w(3, "nxt = paras[pc]()")
        w(3, "if nxt is None:")
        w(4, "if pc == last:")
        w(5, "return")
        w(4, "pc += 1")
        w(3, "elif nxt >= 0:")
        w(4, "pc = nxt")
        w(3, "else:")
        w(4, "pc = -nxt - 1")
        w(4, "if pc == last:")
        w(5, "return")
        w(4, "pc += 1")
        w(2, "raise rt.StopRun()  # ran off the end of the program")
        cls = self.out
        self.out = []
        w(0, "")
        w(0, "")
        w(0, "def run(stdin, stdout, workdir):")
        w(1, '"""Run the program once. stdin/stdout: binary file objects. Returns the exit code."""')
        w(1, "prog = Program(stdin, stdout, workdir)")
        w(1, "try:")
        w(2, "try:")
        w(3, "prog._perform(0, -1)")
        w(3, "code = None")
        w(2, "except rt.StopRun as stop:")
        w(3, "code = stop.code")
        w(2, "if code is None:")
        w(3, "code = prog.%s.int()" % self.names[p.return_code])
        w(2, "return rt.exit_code(code)")
        w(1, "except rt.Abort as abort:")
        w(2, "# the cobc-built program is terminated by its runtime here (see toride_rt)")
        w(2, "return abort.code")
        w(1, "except RecursionError:")
        w(2, "# unbounded PERFORM recursion: the original overflows its stack (SIGSEGV)")
        w(2, "return 139")
        w(1, "except Exception:  # a defect of the translation, never COBOL behaviour")
        w(2, "import traceback")
        w(2, 'sys.stderr.write("toride: internal error in translated program\\n")')
        w(2, "traceback.print_exc()")
        w(2, "return 70")
        w(1, "finally:")
        w(2, "prog.rt.finish()")
        w(0, "")
        w(0, "")
        w(0, 'if __name__ == "__main__":')
        w(1, "sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))")
        tail = self.out
        consts = ["", "# literals and figurative constants"] + self.const_lines + [""] if self.const_lines else []
        return "\n".join(head + consts + cls + body + tail) + "\n"


def _bytes_expr(data):
    """Readable expression for an initial image (runs of one byte are folded)."""
    if not data:
        return 'b""'
    parts = []
    i = 0
    n = len(data)
    lit = bytearray()

    def flush():
        if lit:
            parts.append(repr(bytes(lit)))
            del lit[:]
    while i < n:
        j = i
        while j < n and data[j] == data[i]:
            j += 1
        if j - i >= 16:
            flush()
            parts.append("%r * %d" % (bytes(data[i:i + 1]), j - i))
        else:
            lit.extend(data[i:j])
        i = j
    flush()
    return " + ".join(parts)


def generate(program, out_dir, module_name=None, source_lines=None):
    """Write ``<module_name>.py`` (default: lower-cased PROGRAM-ID) and toride_rt.py into out_dir."""
    if module_name is None:
        module_name = re.sub(r"[^A-Za-z0-9_]", "_", program.program_id or "program").lower()
        if not module_name or module_name[0].isdigit():
            module_name = "p_" + module_name
        if module_name == "toride_rt":
            module_name = "toride_rt_program"
    text = _Gen(program, module_name, source_lines).build()
    compile(text, module_name + ".py", "exec")   # never hand out a file that does not parse
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, module_name + ".py")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    shutil.copyfile(RUNTIME_PATH, os.path.join(out_dir, "toride_rt.py"))
    return path


def translate_file(cobol_path, out_dir):
    with open(cobol_path, "r", encoding="latin-1", newline="") as fh:
        text = fh.read()
    name = os.path.splitext(os.path.basename(cobol_path))[0]
    program = parse_source(text, name=name)
    lines = text.replace("\r\n", "\n").split("\n")
    return generate(program, out_dir, source_lines=lines)


def _safe_text(s):
    """Text copied into comments/docstrings of generated code: keep only harmless characters."""
    import re
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(s))
