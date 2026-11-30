"""IR-level mutation operators.

Every operator is a generator ``op(prog, info)`` yielding :class:`Site` objects
in a deterministic order.  ``Site.apply()`` changes *the program that was
enumerated* in place, at exactly one site; :func:`toride.migrate.mutation.apply_mutant`
therefore enumerates a private deep copy and applies the site with the same id
there, so the caller's IR is never touched.

``OPERATORS`` is the pre-registered operator list (eval/PROTOCOL.md, metric 2).
"""
from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Callable

from toride.migrate.cobol import ir, picture

from . import layout

# (id, what real migration mistake it models [en], [ja])
OPERATORS = [
    ("ROUND-DROP", "ROUNDED lost: the result is truncated instead of rounded",
     "ROUNDED を落とし、四捨五入のはずが切り捨てになる"),
    ("ROUND-ADD", "result rounded where COBOL truncates (round() used for a plain store)",
     "切り捨てのはずの所を四捨五入してしまう"),
    ("SIZEERR-DROP", "ON SIZE ERROR handler lost: overflow is truncated silently instead of taking the handler",
     "ON SIZE ERROR の処理を落とし、桁あふれを黙って切り捨てる"),
    ("SIZEERR-ADD", "overflow keeps the old value where COBOL silently drops the high-order digits",
     "黙って上位桁を落とすはずの所で、桁あふれ時に値を変えない"),
    ("PIC-WIDEN", "one more integer digit (a wider int: COBOL's high-order truncation lost)",
     "整数部を 1 桁広げる（広い整数型を使い、上位桁の切り捨てが消える）"),
    ("PIC-NARROW", "one integer digit fewer (value truncated earlier than in COBOL)",
     "整数部を 1 桁狭める（元より早く上位桁が落ちる）"),
    ("PIC-SCALE", "one decimal place more or fewer (float / precision drift of a stored value)",
     "小数部を 1 桁増減する（浮動小数点・精度のずれ）"),
    ("SIGN-DROP", "signed item treated as unsigned (the sign is lost on store)",
     "符号付き項目を符号なしにする（負の値の符号が消える）"),
    ("SIGN-ADD", "unsigned item treated as signed (COBOL stores the absolute value)",
     "符号なし項目を符号付きにする（絶対値になるはずが負のまま残る）"),
    ("ALNUM-LEN", "PIC X item one byte longer or shorter (character count vs byte count, padding/truncation)",
     "PIC X の長さを 1 バイト増減する（文字数とバイト数の取り違え、詰め・切り捨て）"),
    ("JUST-FLIP", "JUSTIFIED RIGHT toggled (wrong alignment / the wrong end is cut)",
     "JUSTIFIED RIGHT の有無を逆にする（右寄せ・切る側の間違い）"),
    ("EDIT-PIC", "numeric-edited picture subtly different (one Z/9 position, a dropped comma; same width)",
     "編集 PICTURE を 1 か所だけ変える（Z と 9、カンマ抜け。全体の幅は同じ）"),
    ("INIT-VALUE", "wrong initial VALUE (0 vs 1, spaces vs zeros)",
     "初期値 VALUE の間違い（0 と 1、空白とゼロ）"),
    ("REL-BOUNDARY", "comparison off by one boundary (< vs <=, > vs >=)",
     "比較の境界を 1 つずらす（< と <=、> と >=）"),
    ("THRU-BOUND", "88-level / EVALUATE range bound off by one (inclusive vs exclusive THRU)",
     "88 レベル・EVALUATE の THRU 範囲の端を 1 つずらす"),
    ("CONST-NUDGE", "numeric constant mistyped by one unit in the last place",
     "数値定数の最後の桁を 1 だけ変える（定数の写し間違い）"),
    ("ARITH-ORDER", "integer division for an intermediate result (COBOL keeps the decimals)",
     "式の途中の割り算を整数除算にする（COBOL は途中の小数を保つ）"),
    ("MOVE-TRUNC", "alphanumeric MOVE copies one byte fewer/more (slice length off by one)",
     "英数字 MOVE の写す長さを 1 バイトずらす"),
    ("REFMOD-SHIFT", "reference modification off by one (0-based vs 1-based start, or length)",
     "部分参照の開始位置・長さを 1 ずらす（0 始まりと 1 始まりの取り違え）"),
    ("LOOP-BOUND", "loop bound off by one (UNTIL boundary, TEST BEFORE/AFTER, TIMES, FROM)",
     "繰り返しの回数を 1 回ずらす（UNTIL の境界、前判定と後判定、TIMES、FROM）"),
    ("STR-DELIM", "STRING DELIMITED BY SIZE vs SPACE, UNSTRING ALL, INSPECT ALL vs LEADING/FIRST confused",
     "STRING の DELIMITED BY SIZE と SPACE、UNSTRING の ALL、INSPECT の ALL と LEADING/FIRST の取り違え"),
]
OPERATOR_IDS = [o[0] for o in OPERATORS]

STMT_TYPES = (ir.Move, ir.Initialize, ir.SetCondition, ir.SetIndex, ir.Add, ir.Subtract,
              ir.Multiply, ir.Divide, ir.Compute, ir.If, ir.Evaluate, ir.Perform, ir.GoTo,
              ir.Exit, ir.Continue, ir.NextSentence, ir.StopRun, ir.Display, ir.Accept,
              ir.StringStmt, ir.Unstring, ir.Inspect, ir.Open, ir.Read, ir.Write, ir.Close,
              ir.Search)
ARITH = (ir.Add, ir.Subtract, ir.Multiply, ir.Divide, ir.Compute)
_FLIP = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}


@dataclasses.dataclass
class Site:
    operator: str
    line: int
    description: str
    apply: Callable[[], None]


# --------------------------------------------------------------------------
# traversal
# --------------------------------------------------------------------------

def _iter_list(lst):
    for i, s in enumerate(lst):
        yield lst, i, s
        yield from _nested(s)


def _nested(node):
    for f in dataclasses.fields(node):
        v = getattr(node, f.name)
        if isinstance(v, list) and v:
            if isinstance(v[0], STMT_TYPES):
                yield from _iter_list(v)
            else:
                for x in v:
                    if isinstance(x, (ir.WhenClause, ir.SearchWhen)):
                        yield from _nested(x)


def statements(prog):
    """Every statement, pre-order, as (containing list, index, statement)."""
    for sec in prog.sections:
        for par in sec.paragraphs:
            for sent in par.sentences:
                yield from _iter_list(sent.statements)


def own_nodes(node, _root=True):
    """Nodes that belong to a statement itself (not to statements nested in it)."""
    if isinstance(node, ir.Node):
        if not _root and isinstance(node, STMT_TYPES):
            return
        yield node
        for f in dataclasses.fields(node):
            yield from own_nodes(getattr(node, f.name), False)
    elif isinstance(node, list):
        for x in node:
            yield from own_nodes(x, False)


def relations(cond):
    if isinstance(cond, ir.Relation):
        yield cond
    elif isinstance(cond, (ir.And, ir.Or)):
        for c in cond.operands:
            yield from relations(c)
    elif isinstance(cond, ir.Not):
        yield from relations(cond.operand)


class Info:
    """Read-only facts about a program that several operators need."""

    def __init__(self, prog: ir.Program):
        self.prog = prog
        items = prog.items
        self.refs: dict[int, list] = {}
        self.cond_items: set[int] = set()
        self.cond_used: set[tuple] = set()
        self.cmp_lits: dict[int, list] = {}
        for n in ir.walk(prog.sections):
            if isinstance(n, ir.Ref):
                self.refs.setdefault(n.item, []).append(n)
            elif isinstance(n, ir.CondNameRef):
                self.cond_items.add(n.item)
                self.cond_used.add((n.item, n.index))
            elif isinstance(n, ir.Relation):
                for a, b in ((n.left, n.right), (n.right, n.left)):
                    if isinstance(a, ir.Ref) and isinstance(b, ir.NumLit):
                        self.cmp_lits.setdefault(a.item, []).append(b)
            elif isinstance(n, ir.Evaluate):
                for j, sub in enumerate(n.subjects):
                    if sub.mode == "expr" and isinstance(sub.value, ir.Ref):
                        for w in n.whens:
                            for alt in w.alternatives:
                                if j < len(alt) and alt[j].mode == "value":
                                    for x in (alt[j].value, alt[j].high):
                                        if isinstance(x, ir.NumLit):
                                            self.cmp_lits.setdefault(sub.value.item, []).append(x)
        # items used where COBOL requires an integer (subscript, refmod, TIMES, MOD)
        self.int_required: set[int] = set()
        for n in ir.walk(prog.sections):
            exprs = []
            if isinstance(n, ir.Ref):
                exprs = n.subscripts + [n.refmod_start, n.refmod_length]
            elif isinstance(n, ir.Perform):
                exprs = [n.times]
            elif isinstance(n, ir.FuncCall) and n.name == "MOD":
                exprs = n.args
            for e in exprs:
                for x in ir.walk(e):
                    if isinstance(x, ir.Ref):
                        self.int_required.add(x.item)
        self.status_items = {fd.status.item for fd in prog.files if fd.status is not None}
        for i in self.status_items:
            self.refs.setdefault(i, [])
        self.redef_targets = {it.redefines for it in items if it.redefines is not None}
        self.num_stored: set[int] = set()       # targets of arithmetic or MOVE
        self.alnum_moved: set[int] = set()      # MOVE (non-figurative) / UNSTRING INTO targets
        for _l, _i, s in statements(prog):
            if isinstance(s, ARITH):
                for t in s.targets:
                    self.num_stored.add(t.ref.item)
                if isinstance(s, ir.Divide) and s.remainder is not None:
                    self.num_stored.add(s.remainder.item)
            elif isinstance(s, ir.Move):
                for t in s.targets:
                    self.num_stored.add(t.item)
                    if not isinstance(s.source, ir.Figurative):
                        self.alnum_moved.add(t.item)
            elif isinstance(s, ir.Unstring):
                for into in s.intos:
                    self.alnum_moved.add(into.target.item)
        # items whose bytes can matter: referenced ones, their ancestors, descendants
        # and (through REDEFINES) the areas they overlay
        touched: set[int] = set()

        def down(i):
            if i in touched:
                return
            touched.add(i)
            for c in items[i].children:
                down(c)

        for i in list(self.refs) + list(self.cond_items):
            down(i)
            it = items[i]
            chain = [it] + list(layout.ancestors(prog, it))
            for a in chain:
                touched.add(a.id)
                if a.redefines is not None:
                    down(a.redefines)
        self.touched = touched
        self._free: dict[int, bool] = {}

    def item(self, ref) -> ir.DataItem:
        return self.prog.items[ref.item]

    def used(self, it) -> bool:
        return it.id in self.refs or it.id in self.cond_items

    def free(self, it) -> bool:
        """May the byte length of ``it`` change without any other observable effect?"""
        r = self._free.get(it.id)
        if r is None:
            r = self._free[it.id] = self._compute_free(it)
        return r

    def _compute_free(self, it) -> bool:
        prog = self.prog
        root = prog.items[it.record]
        if root.section != "WORKING-STORAGE" or root.file is not None or it.id in self.status_items:
            return False
        if it.redefines is not None or it.id in self.redef_targets:
            return False
        for a in layout.ancestors(prog, it):
            if a.redefines is not None or a.id in self.redef_targets:
                return False
            if a.id in self.refs or a.id in self.cond_items or a.value is not None or a.conditions:
                return False
        return True

    def resize_mode(self, it, new_len, allow_filler=False):
        """'same' | 'free' | the absorbing FILLER item | None (not layout-safe)."""
        delta = new_len - it.length
        if delta == 0:
            return "same"
        if self.free(it):
            return "free"
        if not allow_filler or it.parent is None or it.occurs or it.redefines is not None \
                or it.id in self.redef_targets or it.id in self.status_items:
            return None
        sibs = self.prog.items[it.parent].children
        k = sibs.index(it.id)
        if k + 1 >= len(sibs):
            return None
        f = self.prog.items[sibs[k + 1]]
        if layout.is_blank_filler(self.prog, f, self.redef_targets) and f.length - delta >= 1:
            return f
        return None


# --------------------------------------------------------------------------
# literal helpers
# --------------------------------------------------------------------------

def _split(lit: ir.NumLit):
    txt = lit.value
    neg = txt.startswith("-")
    body = txt.lstrip("+-")
    ip, _, fp = body.partition(".")
    return neg, ip, fp


def lit_add(lit: ir.NumLit, units: int) -> ir.NumLit:
    """``lit`` plus ``units`` units in its last place (same number of decimals)."""
    neg, ip, fp = _split(lit)
    n = int((ip + fp) or "0") * (-1 if neg else 1) + units
    s = str(abs(n)).rjust(max(len(ip) + len(fp), len(fp) + (1 if ip else 0)), "0")
    ip2 = s[:len(s) - len(fp)]
    fp2 = s[len(s) - len(fp):]
    value = ("-" if n < 0 else "") + ip2 + ("." + fp2 if fp else "")
    return ir.NumLit(value=value, digits=len(ip2) + len(fp2), scale=len(fp2),
                     signed=lit.signed or n < 0)


def lit_nudge(lit: ir.NumLit) -> ir.NumLit:
    """Magnitude changed by one unit in the last place, digit count kept."""
    neg, ip, fp = _split(lit)
    last = (ip + fp)[-1:] or "0"
    up = last != "9"
    return lit_add(lit, (1 if up else -1) * (-1 if neg else 1))


def _is_zero(lit: ir.NumLit) -> bool:
    return Decimal(lit.value) == 0


def _fits(lit, int_digits, scale, signed) -> bool:
    if not isinstance(lit, ir.NumLit):
        return True
    neg, ip, fp = _split(lit)
    ip, fp = ip.lstrip("0"), fp.rstrip("0")
    if neg and not signed and (ip or fp):
        return False
    return len(ip) <= int_digits and len(fp) <= scale


def _lits_fit(info, it, digits, scale, signed) -> bool:
    lits = list(info.cmp_lits.get(it.id, []))
    if it.value is not None:
        lits.append(it.value)
    for c in it.conditions:
        for v in c.values:
            lits.append(v.low)
            if v.high is not None:
                lits.append(v.high)
    return all(_fits(x, digits - scale, scale, signed) for x in lits)


def _expr_scale(info, e):
    """Number of decimals an arithmetic expression can produce, None if unknown."""
    if isinstance(e, ir.NumLit):
        return e.scale
    if isinstance(e, ir.IndexRef):
        return 0
    if isinstance(e, ir.Ref):
        it = info.item(e)
        if it.category == "numeric" and e.refmod_start is None:
            return it.scale
        return None
    if isinstance(e, ir.UnaryOp):
        return _expr_scale(info, e.operand)
    if isinstance(e, ir.BinOp):
        a, b = _expr_scale(info, e.left), _expr_scale(info, e.right)
        if a is None or b is None or e.op in ("/", "**"):
            return None
        return a + b if e.op == "*" else max(a, b)
    if isinstance(e, ir.FuncCall) and e.name in ("LENGTH", "INTEGER", "INTEGER-PART"):
        return 0
    return None


def _max_scale(info, exprs):
    out = 0
    for e in exprs:
        s = _expr_scale(info, e)
        if s is None:
            return None
        out = max(out, s)
    return out


def _tname(ref) -> str:
    return ref.name


# --------------------------------------------------------------------------
# arithmetic statements
# --------------------------------------------------------------------------

def _result_scale(info, s, t):
    """Decimals of the value stored into target ``t`` of statement ``s`` (None = unknown)."""
    if isinstance(s, ir.Add):
        return _max_scale(info, s.operands + ([] if s.giving else [t.ref]))
    if isinstance(s, ir.Subtract):
        return _max_scale(info, s.operands + ([s.minuend] if s.giving else [t.ref]))
    if isinstance(s, ir.Multiply):
        a = _expr_scale(info, s.left)
        b = _expr_scale(info, s.right if s.giving else t.ref)
        return None if a is None or b is None else a + b
    if isinstance(s, ir.Compute):
        return _expr_scale(info, s.expr)
    return None


def op_round(prog, info):
    for _lst, _i, s in statements(prog):
        if not isinstance(s, ARITH):
            continue
        for t in s.targets:
            if t.rounded:
                def fn(t=t):
                    t.rounded = False
                yield Site("ROUND-DROP", s.line, "%s %s: ROUNDED removed (truncate)" % (
                    s.kind.upper(), _tname(t.ref)), fn)
                continue
            if isinstance(s, ir.Divide) and s.remainder is not None:
                continue
            rs = _result_scale(info, s, t)
            if rs is not None and rs <= info.item(t.ref).scale:
                continue        # nothing to round: identical behaviour

            def fn(t=t):
                t.rounded = True
            yield Site("ROUND-ADD", s.line, "%s %s: ROUNDED added" % (s.kind.upper(), _tname(t.ref)), fn)


def op_sizeerr(prog, info):
    for lst, i, s in statements(prog):
        if not isinstance(s, ARITH):
            continue
        names = ",".join(_tname(t.ref) for t in s.targets)
        if s.on_size_error is not None or s.not_on_size_error is not None:
            def fn(lst=lst, i=i, s=s):
                tail = list(s.not_on_size_error or [])
                s.on_size_error = None
                s.not_on_size_error = None
                lst[i + 1:i + 1] = tail
            yield Site("SIZEERR-DROP", s.line,
                       "%s %s: [NOT] ON SIZE ERROR removed (silent truncation)" % (s.kind.upper(), names), fn)
        else:
            def fn(s=s):
                s.on_size_error = [ir.Continue(line=s.line)]
            yield Site("SIZEERR-ADD", s.line,
                       "%s %s: overflow leaves the target unchanged" % (s.kind.upper(), names), fn)


def op_const(prog, info):
    def lits(e):
        if isinstance(e, ir.NumLit):
            yield e
        elif isinstance(e, ir.BinOp):
            yield from lits(e.left)
            yield from lits(e.right)
        elif isinstance(e, ir.UnaryOp):
            yield from lits(e.operand)
        elif isinstance(e, ir.FuncCall) and e.name != "LENGTH":
            for a in e.args:
                yield from lits(a)

    for _lst, _i, s in statements(prog):
        if isinstance(s, ir.Add):
            roots = s.operands
        elif isinstance(s, ir.Subtract):
            roots = s.operands + [s.minuend]
        elif isinstance(s, ir.Multiply):
            roots = [s.left, s.right]
        elif isinstance(s, ir.Divide):
            roots = [s.dividend, s.divisor]
        elif isinstance(s, ir.Compute):
            roots = [s.expr]
        elif isinstance(s, ir.Move):
            roots = [s.source]
        else:
            continue
        for r in roots:
            for lit in lits(r):
                new = lit_nudge(lit)
                if isinstance(s, ir.Divide) and lit is s.divisor and _is_zero(new):
                    continue

                def fn(lit=lit, new=new):
                    lit.value, lit.digits, lit.scale, lit.signed = new.value, new.digits, new.scale, new.signed
                yield Site("CONST-NUDGE", s.line, "%s: literal %s -> %s" % (s.kind.upper(), lit.value, new.value), fn)


def op_arith_order(prog, info):
    for _lst, _i, s in statements(prog):
        if not isinstance(s, ir.Compute):
            continue
        found = []

        def visit(e, setter, is_root):
            if isinstance(e, ir.BinOp):
                if e.op == "/":
                    found.append((e, setter, is_root))
                visit(e.left, lambda v, e=e: setattr(e, "left", v), False)
                visit(e.right, lambda v, e=e: setattr(e, "right", v), False)
            elif isinstance(e, ir.UnaryOp):
                visit(e.operand, lambda v, e=e: setattr(e, "operand", v), False)

        visit(s.expr, lambda v, s=s: setattr(s, "expr", v), True)
        for e, setter, is_root in found:
            if is_root and all(not t.rounded and info.item(t.ref).scale == 0 for t in s.targets):
                continue        # the store truncates to an integer anyway

            def fn(e=e, setter=setter, line=s.line):
                # INTEGER-PART(a / b) written as (a - REM(a, b)) / b, which both back ends accept
                a2, b2 = ir.from_dict(e.left.to_dict()), ir.from_dict(e.right.to_dict())
                rem = ir.FuncCall(name="REM", args=[a2, b2], line=line)
                setter(ir.BinOp(op="/", left=ir.BinOp(op="-", left=e.left, right=rem), right=e.right))
            yield Site("ARITH-ORDER", s.line, "COMPUTE %s: quotient truncated to an integer" % (
                ",".join(_tname(t.ref) for t in s.targets)), fn)


# --------------------------------------------------------------------------
# data items
# --------------------------------------------------------------------------

def _elementary(prog, info):
    for it in prog.items:
        if it.section == "SPECIAL" or it.children or it.category == "group":
            continue
        if info.used(it):
            yield it


def _reshape_site(prog, info, it, op, digits, scale, signed, what):
    if not (1 <= digits <= 18 and 0 <= scale <= digits):
        return None
    sep = it.sign_separate and signed
    new_len = layout.numeric_length(digits, signed, it.usage, sep)
    if info.resize_mode(it, new_len) is None:
        return None
    if not _lits_fit(info, it, digits, scale, signed):
        return None
    new_pic = layout.numeric_pic(digits, scale, signed)

    def fn():
        layout.set_numeric(it, digits, scale, signed)
        layout.relayout(prog)
    return Site(op, it.line, "%s: PIC %s -> %s (%s)" % (it.name, it.pic, new_pic, what), fn)


def op_pic(prog, info):
    for it in _elementary(prog, info):
        if it.category != "numeric":
            continue
        d, sc, sg = it.digits, it.scale, it.signed
        cands = [("PIC-WIDEN", d + 1, sc, sg, "one more integer digit"),
                 ("PIC-NARROW", d - 1, sc, sg, "one integer digit fewer") if d - sc >= 2 else None,
                 ("PIC-SCALE", d + 1, sc + 1, sg, "one more decimal place")
                 if sc > 0 or it.id not in info.int_required else None,
                 ("PIC-SCALE", d - 1, sc - 1, sg, "one decimal place fewer") if sc >= 1 else None]
        if sg:
            cands.append(("SIGN-DROP", d, sc, False, "unsigned"))
        elif it.id in info.num_stored:
            cands.append(("SIGN-ADD", d, sc, True, "signed"))
        for c in cands:
            if c is None:
                continue
            site = _reshape_site(prog, info, it, *c)
            if site is not None:
                yield site


def op_alnum_len(prog, info):
    for it in _elementary(prog, info):
        if it.category not in ("alphanumeric", "alphabetic") or not it.pic_expanded:
            continue
        if len(set(it.pic_expanded)) != 1 or it.pic_expanded[0] not in "XA":
            continue
        for delta in (1, -1):
            n = it.length + delta
            if n < 1:
                continue
            if delta < 0:
                if any(r.refmod_start is not None for r in info.refs.get(it.id, [])):
                    continue
                vals = [it.value] + [x for c in it.conditions for v in c.values for x in (v.low, v.high)]
                if any(isinstance(v, ir.StrLit) and len(v.value) > n for v in vals):
                    continue
            mode = info.resize_mode(it, n, allow_filler=True)
            if mode is None:
                continue

            def fn(it=it, n=n, delta=delta, mode=mode):
                layout.set_alnum_length(it, n)
                if isinstance(mode, ir.DataItem):
                    layout.set_alnum_length(mode, mode.length - delta)
                layout.relayout(prog)
            how = "" if not isinstance(mode, ir.DataItem) else ", taken from the next FILLER"
            yield Site("ALNUM-LEN", it.line, "%s: length %d -> %d%s" % (it.name, it.length, n, how), fn)


def op_just(prog, info):
    for it in _elementary(prog, info):
        if it.category != "alphanumeric" or it.id not in info.alnum_moved:
            continue

        def fn(it=it):
            it.justified_right = not it.justified_right
        yield Site("JUST-FLIP", it.line, "%s: JUSTIFIED RIGHT %s" % (
            it.name, "removed" if it.justified_right else "added"), fn)


def edit_variants(pic: str):
    """Subtle same-width variants of an expanded numeric-edited picture: [(what, new)]."""
    out = []
    body = pic.replace("CR", "cr").replace("DB", "db")     # keep C/R/D/B of CR/DB out of the way
    dp = len(body)
    for k, ch in enumerate(body):
        if ch in ".V":
            dp = k
            break
    ipart, frac = body[:dp], body[dp:]
    floating = [c for c in "+-$" if ipart.count(c) >= 2]
    sup = [k for k, ch in enumerate(ipart)
           if ch in "Z*" or (ch in floating and ipart.count(ch) >= 3 and ipart.index(ch) != k)]
    if sup and not any(c in frac for c in "Z*") and not any(c in frac for c in floating):
        k = sup[-1]
        out.append(("zero suppression ends one position earlier", body[:k] + "9" + body[k + 1:]))
    elif not sup and not floating and ipart.count("9") >= 2 and "Z" not in body and "*" not in body:
        k = ipart.index("9")
        if all(c in "+-$" for c in ipart[:k]):
            out.append(("leading zero suppressed", body[:k] + "Z" + body[k + 1:]))
    k = ipart.find(",")
    if k > 0:
        left = ipart[k - 1]
        if left in "Z9*" or left in floating:
            out.append(("comma dropped", body[:k] + left + body[k + 1:]))
    return [(w, p.replace("cr", "CR").replace("db", "DB")) for w, p in out]


def op_edit_pic(prog, info):
    for it in _elementary(prog, info):
        if it.category != "numeric-edited" or not it.pic_expanded:
            continue
        for what, new in edit_variants(it.pic_expanded):
            try:
                a = picture.analyze(new)
            except Exception:
                continue
            if a["category"] != "numeric-edited" or a["size"] != it.length or a["expanded"] != new:
                continue

            def fn(it=it, new=new, a=a):
                it.pic = it.pic_expanded = new
                it.digits, it.scale, it.signed = a["digits"], a["scale"], a["signed"]
            yield Site("EDIT-PIC", it.line, "%s: PIC %s -> %s (%s)" % (it.name, it.pic_expanded, new, what), fn)


def op_init_value(prog, info):
    for it in prog.items:
        v = it.value
        if v is None or it.section == "SPECIAL" or it.id not in info.touched:
            continue
        new = None
        if isinstance(v, ir.NumLit) and it.category == "numeric":
            new = lit_add(v, 1) if _is_zero(v) else lit_add(v, 1 if v.value.startswith("-") else -1)
            if not _fits(new, it.digits - it.scale, it.scale, it.signed):
                continue
        elif isinstance(v, ir.Figurative) and v.name == "ZERO":
            if it.category == "numeric":
                new = ir.NumLit(value="1", digits=1, scale=0)
            elif it.category in ("alphanumeric", "group"):
                new = ir.Figurative(name="SPACE")
        elif isinstance(v, ir.Figurative) and v.name == "SPACE":
            if it.category in ("alphanumeric", "group"):
                new = ir.Figurative(name="ZERO")
        elif isinstance(v, ir.StrLit) and v.value and it.category in ("alphanumeric", "group"):
            if set(v.value) == {" "}:
                new = ir.StrLit(value="0" * len(v.value))
            elif set(v.value) == {"0"}:
                new = ir.StrLit(value=" " * len(v.value))
        if new is None:
            continue

        def show(x):
            return x.name if isinstance(x, ir.Figurative) else repr(x.value)

        def fn(it=it, new=new):
            it.value = new
        yield Site("INIT-VALUE", it.line, "%s: VALUE %s -> %s" % (it.name, show(v), show(new)), fn)


# --------------------------------------------------------------------------
# conditions, ranges, loops
# --------------------------------------------------------------------------

def _flip_sites(op, line, cond, where):
    for r in relations(cond):
        if r.op in _FLIP:
            def fn(r=r):
                r.op = _FLIP[r.op]
            yield Site(op, line, "%s: %s -> %s" % (where, r.op, _FLIP[r.op]), fn)


def op_rel(prog, info):
    for _lst, _i, s in statements(prog):
        if isinstance(s, ir.If):
            yield from _flip_sites("REL-BOUNDARY", s.line, s.cond, "IF")
        elif isinstance(s, ir.Evaluate):
            for sub in s.subjects:
                if sub.mode == "cond":
                    yield from _flip_sites("REL-BOUNDARY", s.line, sub.value, "EVALUATE")
            for w in s.whens:
                for alt in w.alternatives:
                    for obj in alt:
                        if obj.mode == "cond":
                            yield from _flip_sites("REL-BOUNDARY", w.line or s.line, obj.value, "WHEN")
        elif isinstance(s, ir.Search) and not s.all:
            for w in s.whens:
                yield from _flip_sites("REL-BOUNDARY", s.line, w.cond, "SEARCH WHEN")


def _range_sites(line, holder, lo_attr, hi_attr, where):
    lo, hi = getattr(holder, lo_attr), getattr(holder, hi_attr)
    if hi is None:
        return
    both = isinstance(lo, ir.NumLit) and isinstance(hi, ir.NumLit)
    for attr, old, units in ((lo_attr, lo, 1), (hi_attr, hi, -1)):
        if not isinstance(old, ir.NumLit):
            continue
        new = lit_add(old, units)
        if new.value.startswith("-") != old.value.startswith("-"):
            continue
        if both:
            a = Decimal(new.value) if attr == lo_attr else Decimal(lo.value)
            b = Decimal(new.value) if attr == hi_attr else Decimal(hi.value)
            if a > b:
                continue

        def fn(attr=attr, new=new):
            setattr(holder, attr, new)
        yield Site("THRU-BOUND", line, "%s: %s bound %s -> %s" % (
            where, "low" if attr == lo_attr else "high", old.value, new.value), fn)


def op_thru(prog, info):
    for it in prog.items:
        for k, c in enumerate(it.conditions):
            if (it.id, k) not in info.cond_used:
                continue
            for v in c.values:
                yield from _range_sites(c.line or it.line, v, "low", "high", "88 %s" % c.name)
    for _lst, _i, s in statements(prog):
        if isinstance(s, ir.Evaluate):
            for w in s.whens:
                for alt in w.alternatives:
                    for obj in alt:
                        if obj.mode == "value":
                            yield from _range_sites(w.line or s.line, obj, "value", "high", "WHEN ... THRU")


def op_loop(prog, info):
    for _lst, _i, s in statements(prog):
        if not isinstance(s, ir.Perform):
            continue
        if isinstance(s.times, ir.NumLit) and s.times.scale == 0:
            for units in (1, -1):
                new = lit_add(s.times, units)
                if int(new.value) < 1:
                    continue

                def fn(s=s, new=new):
                    s.times = new
                yield Site("LOOP-BOUND", s.line, "PERFORM %s TIMES -> %s TIMES" % (s.times.value, new.value), fn)
        if s.until is not None:
            yield from _flip_sites("LOOP-BOUND", s.line, s.until, "PERFORM UNTIL")

            def fn(s=s):
                s.test_after = not s.test_after
            yield Site("LOOP-BOUND", s.line, "PERFORM UNTIL: WITH TEST %s" % (
                "BEFORE" if s.test_after else "AFTER"), fn)
        for vc in s.varying:
            yield from _flip_sites("LOOP-BOUND", s.line, vc.until, "PERFORM VARYING ... UNTIL")
            if isinstance(vc.start, ir.NumLit) and vc.start.scale == 0:
                new = lit_add(vc.start, 1)

                def fn(vc=vc, new=new):
                    vc.start = new
                yield Site("LOOP-BOUND", s.line, "PERFORM VARYING: FROM %s -> FROM %s" % (
                    vc.start.value, new.value), fn)


# --------------------------------------------------------------------------
# strings
# --------------------------------------------------------------------------

def _refmod_sites(op, line, r, info, what):
    """Off-by-one variants of a reference modification with literal bounds."""
    ln, st = r.refmod_length, r.refmod_start
    if not (isinstance(ln, ir.NumLit) and ln.scale == 0):
        return
    it = info.item(r)
    size = it.length
    n = int(ln.value)
    s0 = int(st.value) if isinstance(st, ir.NumLit) and st.scale == 0 else None
    if op == "REFMOD-SHIFT" and s0 is not None and s0 + n <= size:
        new = lit_add(st, 1)

        def fn(r=r, new=new):
            r.refmod_start = new
        yield Site(op, line, "%s %s(%s:%s) -> (%s:%s)" % (what, r.name, st.value, n, new.value, n), fn)
        return
    if n >= 2:
        new = lit_add(ln, -1)

        def fn(r=r, new=new):
            r.refmod_length = new
        yield Site(op, line, "%s %s(..:%d) -> (..:%s)" % (what, r.name, n, new.value), fn)
    elif s0 is not None and s0 + n <= size:
        new = lit_add(ln, 1)

        def fn(r=r, new=new):
            r.refmod_length = new
        yield Site(op, line, "%s %s(..:%d) -> (..:%s)" % (what, r.name, n, new.value), fn)


_BYTES = ("alphanumeric", "alphabetic", "group")


def op_move_trunc(prog, info):
    for _lst, _i, s in statements(prog):
        if not isinstance(s, ir.Move):
            continue
        src = s.source
        refs = ([src] if isinstance(src, ir.Ref) else []) + list(s.targets)
        for r in refs:
            if r.refmod_start is not None:
                yield from _refmod_sites("MOVE-TRUNC", s.line, r, info, "MOVE")
        if isinstance(src, ir.Ref) and src.refmod_start is None and len(s.targets) == 1:
            t = s.targets[0]
            si, ti = info.item(src), info.item(t)
            if (t.refmod_start is None and si.category in _BYTES and ti.category in _BYTES
                    and not ti.justified_right and 2 <= ti.length < si.length
                    and (len(src.subscripts) == len(si.dims))):
                n = ti.length - 1

                def fn(src=src, n=n):
                    src.refmod_start = ir.NumLit(value="1", digits=1, scale=0)
                    src.refmod_length = ir.NumLit(value=str(n), digits=len(str(n)), scale=0)
                yield Site("MOVE-TRUNC", s.line, "MOVE %s TO %s: copies %d bytes instead of %d" % (
                    src.name, t.name, n, ti.length), fn)


def op_refmod(prog, info):
    for _lst, _i, s in statements(prog):
        if isinstance(s, ir.Move):
            continue
        for n in own_nodes(s):
            if isinstance(n, ir.Ref) and n.refmod_start is not None:
                yield from _refmod_sites("REFMOD-SHIFT", s.line, n, info, s.kind.upper())


def _may_hold_space(info, v) -> bool:
    if isinstance(v, ir.StrLit):
        return " " in v.value
    if isinstance(v, ir.Ref):
        return v.refmod_start is not None or info.item(v).category != "numeric"
    return isinstance(v, ir.FuncCall)


def op_str_delim(prog, info):
    for _lst, _i, s in statements(prog):
        if isinstance(s, ir.StringStmt):
            for src in s.sources:
                d = src.delimiter
                name = getattr(src.value, "name", None) or repr(getattr(src.value, "value", "?"))
                if d is None:
                    if not _may_hold_space(info, src.value):
                        continue

                    def fn(src=src):
                        src.delimiter = ir.Figurative(name="SPACE")
                    yield Site("STR-DELIM", s.line, "STRING %s: DELIMITED BY SIZE -> SPACE" % name, fn)
                elif (isinstance(d, ir.Figurative) and d.name == "SPACE") or \
                        (isinstance(d, ir.StrLit) and d.value == " "):
                    def fn(src=src):
                        src.delimiter = None
                    yield Site("STR-DELIM", s.line, "STRING %s: DELIMITED BY SPACE -> SIZE" % name, fn)
        elif isinstance(s, ir.Unstring):
            for d in s.delimiters:
                def fn(d=d):
                    d.all = not d.all
                yield Site("STR-DELIM", s.line, "UNSTRING: DELIMITED BY %s" % (
                    "ALL removed" if d.all else "ALL added"), fn)
        elif isinstance(s, ir.Inspect):
            swap = {"ALL": "LEADING", "LEADING": "ALL", "FIRST": "ALL"}
            for kind, entries in (("TALLYING", s.tallying), ("REPLACING", s.replacing)):
                for e in entries:
                    if e.mode in swap and not (kind == "TALLYING" and e.mode == "FIRST"):
                        def fn(e=e, m=swap[e.mode]):
                            e.mode = m
                        yield Site("STR-DELIM", s.line, "INSPECT %s %s -> %s" % (kind, e.mode, swap[e.mode]), fn)


GENERATORS = [op_round, op_sizeerr, op_pic, op_alnum_len, op_just, op_edit_pic, op_init_value,
              op_rel, op_thru, op_const, op_arith_order, op_move_trunc, op_refmod, op_loop,
              op_str_delim]


def sites(prog: ir.Program) -> list[tuple[str, Site]]:
    """All (mutant id, site) of ``prog``: operators in OPERATORS order, sites in
    program order; the id is ``OP@L<line>#<n>`` (n counts the sites of that
    operator on that line)."""
    info = Info(prog)
    by_op: dict[str, list] = {o: [] for o in OPERATOR_IDS}
    for gen in GENERATORS:
        for site in gen(prog, info):
            by_op[site.operator].append(site)
    out = []
    for op in OPERATOR_IDS:
        seen: dict[int, int] = {}
        for site in by_op[op]:
            n = seen.get(site.line, 0)
            seen[site.line] = n + 1
            out.append(("%s@L%d#%d" % (op, site.line, n), site))
    return out
