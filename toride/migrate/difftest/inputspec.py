"""Lightweight, tolerant scanner: what input does a COBOL program read?

This is deliberately NOT a parser.  It works at token level, never fails on
syntax it does not know, and is independent of ``toride.migrate.cobol`` so the
verifier also works on programs the translator rejects.  Anything it cannot
figure out degrades to "a line of PIC X(80)".

It extracts an :class:`InputSpec`:

* stdin: the ACCEPT statements in source order, each with the byte layout of
  its target (an elementary item, or the elementary fields of a group item),
  and whether the ACCEPT sits inside a loop;
* files: every file opened INPUT (or SELECTed and READ) with its literal file
  name and FD record layout(s);
* interesting literals: constants the PROCEDURE DIVISION compares against
  (relational conditions, 88-levels, EVALUATE ... WHEN), attached to the field
  they are compared with when that is known;
* terminators: field/value pairs that end an input loop (from UNTIL conditions).
"""
from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field

MAX_LEAVES = 400          # expansion cap for OCCURS
DEFAULT_LINE = 80

# --------------------------------------------------------------------------
# data model
# --------------------------------------------------------------------------


@dataclass
class FieldSpec:
    """One elementary field inside a record (byte ``offset``/``length``)."""

    name: str
    offset: int
    length: int
    category: str = "alphanumeric"   # numeric | alphanumeric | alphabetic | edited | binary
    pic: str = ""
    digits: int = 0
    scale: int = 0                   # digits after the implied decimal point
    signed: bool = False
    sign_leading: bool = False
    sign_separate: bool = False
    usage: str = "DISPLAY"           # DISPLAY | COMP | COMP-3 | COMP-5
    filler: bool = False
    literals: list[str] = field(default_factory=list)   # values compared with this field
    aliases: list[str] = field(default_factory=list)    # other names of the same bytes (REDEFINES)
    also_text: bool = False          # declared PIC X and redefined as a number (validated input)


@dataclass
class RecordLayout:
    """The byte layout one ACCEPT or one file record expects."""

    name: str
    length: int
    fields: list[FieldSpec]
    is_group: bool = False
    literals: list[str] = field(default_factory=list)   # whole-record values (group 88s, ...)
    known: bool = True               # False: the target was not found, PIC X(80) assumed
    delimiter: str | None = None     # set when the record is split by UNSTRING ... DELIMITED BY
    aliases: list[str] = field(default_factory=list)

    @property
    def fixed(self) -> bool:
        """True for a fixed-column record (fields live at byte offsets)."""
        return self.is_group and self.delimiter is None

    def field(self, name: str) -> FieldSpec | None:
        for f in self.fields:
            if f.name == name:
                return f
        return None


@dataclass
class AcceptSpec:
    target: str
    layout: RecordLayout
    in_loop: bool = False
    line: int = 0


@dataclass
class FileSpec:
    select_name: str
    file_name: str
    name_is_literal: bool
    layouts: list[RecordLayout]
    record_length: int
    opened_input: bool = True


@dataclass
class Terminator:
    """Setting ``field`` of ACCEPT number ``accept_index`` to ``value`` ends a loop."""

    accept_index: int
    field: str
    value: str
    strong: bool = True     # True: taken from an UNTIL condition; False: merely compared


@dataclass
class InputSpec:
    program_id: str = ""
    accepts: list[AcceptSpec] = field(default_factory=list)
    files: list[FileSpec] = field(default_factory=list)
    numeric_literals: list[str] = field(default_factory=list)
    string_literals: list[str] = field(default_factory=list)
    table_keys: list[str] = field(default_factory=list)   # keys of VALUE-initialised lookup tables
    terminators: list[Terminator] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def reads_stdin(self) -> bool:
        return bool(self.accepts)


# --------------------------------------------------------------------------
# source text -> tokens
# --------------------------------------------------------------------------
@dataclass
class Tok:
    kind: str      # word | num | str | op | dot | pic
    text: str      # words upper-cased; str = the literal's content
    line: int


_FREE_HINT = re.compile(r">>\s*SOURCE\s+(FORMAT\s+)?(IS\s+)?FREE", re.I)
_DIVISION_AT_COL1 = re.compile(r"^(IDENTIFICATION|ID|DATA|PROCEDURE|ENVIRONMENT)\s+DIVISION", re.I)


def _logical_lines(text: str) -> list[tuple[int, str]]:
    raw = text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(8).split("\n")
    free = any(_FREE_HINT.search(l) for l in raw[:20]) or any(_DIVISION_AT_COL1.match(l) for l in raw)
    out: list[tuple[int, str]] = []
    for no, line in enumerate(raw, 1):
        if free:
            body = line
            if body.lstrip().startswith(("*>", ">>")):
                continue
        else:
            if len(line) < 7:
                continue
            ind = line[6]
            if ind in "*/$" or ind in "dD":
                continue
            body = line[7:72]
            if ind == "-" and out:
                # continuation line: glue to the previous one (literals: drop the reopening quote)
                cont = body.lstrip()
                prev_no, prev = out[-1]
                if cont[:1] in "\"'" and (prev.count(cont[0]) % 2 == 1):
                    cont = cont[1:]
                    out[-1] = (prev_no, prev + cont)
                else:
                    out[-1] = (prev_no, prev.rstrip() + cont)
                continue
        out.append((no, body))
    return out


_TOKEN = re.compile(
    r"""
      (?P<cmt>\*>.*$)
    | (?P<str>[A-Za-z]?"(?:[^"]|"")*"|[A-Za-z]?'(?:[^']|'')*')
    | (?P<badstr>["'].*$)
    | (?P<num>\d+\.\d+|\.\d+)
    | (?P<word>[A-Za-z0-9]+(?:[-_]+[A-Za-z0-9]+)*)
    | (?P<op><=|>=|<>|\*\*|[=<>()+\-*/:])
    | (?P<dot>\.)
    | (?P<skip>[\s,;]+)
    | (?P<other>.)
    """,
    re.X,
)
_PIC_BODY = re.compile(r"\s+(?:IS\s+)?(\S+)", re.I)


def tokenize(text: str) -> list[Tok]:
    toks: list[Tok] = []
    for no, line in _logical_lines(text):
        pos = 0
        n = len(line)
        while pos < n:
            m = _TOKEN.match(line, pos)
            if not m:
                break
            pos = m.end()
            kind = m.lastgroup
            s = m.group()
            if kind in ("skip", "other"):
                continue
            if kind == "cmt":
                break
            if kind == "str":
                q = s.find('"') if '"' in s[:2] else s.find("'")
                quote = s[q]
                toks.append(Tok("str", s[q + 1:-1].replace(quote * 2, quote), no))
            elif kind == "badstr":
                toks.append(Tok("str", s[1:].rstrip(), no))
            elif kind == "word":
                up = s.upper()
                if up in ("PIC", "PICTURE"):
                    toks.append(Tok("word", "PIC", no))
                    pm = _PIC_BODY.match(line, pos)
                    if pm:
                        body = pm.group(1)
                        pos = pm.end()
                        ends = body.endswith(".")
                        body = body.rstrip(".,;")
                        toks.append(Tok("pic", body.upper(), no))
                        if ends:
                            toks.append(Tok("dot", ".", no))
                elif up.isdigit():
                    toks.append(Tok("num", up, no))
                else:
                    toks.append(Tok("word", up, no))
            else:
                toks.append(Tok(kind, s, no))
    return toks


# --------------------------------------------------------------------------
# PICTURE analysis
# --------------------------------------------------------------------------
_REPEAT = re.compile(r"(.)\((\d+)\)")


def expand_pic(pic: str) -> str:
    prev = None
    while prev != pic:
        prev = pic
        pic = _REPEAT.sub(lambda m: m.group(1) * min(int(m.group(2)), 100000), pic, count=1)
    return pic


def analyze_pic(pic: str) -> dict:
    """Category, display length, digits, scale and sign of a PICTURE string."""
    p = expand_pic(pic.upper())
    symbols = set(p)
    if symbols <= set("9SVP"):
        digits = p.count("9")
        scale = p.split("V", 1)[1].count("9") if "V" in p else 0
        if "V" not in p:
            scale -= 0  # trailing P scaling is ignored (rare); value domain stays digits
        return {"category": "numeric", "length": digits, "digits": digits, "scale": scale,
                "signed": "S" in p}
    if symbols <= set("A"):
        return {"category": "alphabetic", "length": len(p), "digits": 0, "scale": 0, "signed": False}
    if symbols <= set("XA9"):
        return {"category": "alphanumeric", "length": len(p), "digits": 0, "scale": 0, "signed": False}
    length = len(p.replace("V", "").replace("P", ""))
    return {"category": "edited", "length": length, "digits": 0, "scale": 0, "signed": False}


def _usage_size(usage: str, digits: int, display_len: int) -> int:
    if usage == "COMP-3":
        return digits // 2 + 1
    if usage in ("COMP", "COMP-5"):
        return 2 if digits <= 4 else 4 if digits <= 9 else 8
    return display_len


# --------------------------------------------------------------------------
# DATA DIVISION
# --------------------------------------------------------------------------
@dataclass
class _Node:
    level: int
    name: str
    pic: str = ""
    usage: str = ""
    sign_leading: bool | None = None
    sign_separate: bool = False
    occurs: int = 1
    redefines: str = ""
    values: list[str] = field(default_factory=list)       # VALUE clause (first literal)
    cond_values: list[str] = field(default_factory=list)  # from subordinate 88 levels
    cond_names: dict[str, list[str]] = field(default_factory=dict)
    children: list["_Node"] = field(default_factory=list)
    parent: "_Node | None" = None
    fd: str = ""
    size: int = 0
    line: int = 0


_FIGURATIVE = {
    "ZERO": "0", "ZEROS": "0", "ZEROES": "0", "SPACE": " ", "SPACES": " ",
}
_USAGES = {
    "COMP": "COMP", "COMPUTATIONAL": "COMP", "BINARY": "COMP", "COMP-4": "COMP",
    "COMPUTATIONAL-4": "COMP", "COMP-3": "COMP-3", "COMPUTATIONAL-3": "COMP-3",
    "PACKED-DECIMAL": "COMP-3", "COMP-5": "COMP-5", "COMPUTATIONAL-5": "COMP-5",
    "DISPLAY": "DISPLAY",
}


def _literal_text(tok: Tok) -> str | None:
    if tok.kind in ("str", "num"):
        return tok.text
    if tok.kind == "word" and tok.text in _FIGURATIVE:
        return _FIGURATIVE[tok.text]
    return None


def _split_sentences(toks: list[Tok]) -> list[list[Tok]]:
    out, cur = [], []
    for t in toks:
        if t.kind == "dot":
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    return out


class _DataDivision:
    def __init__(self) -> None:
        self.roots: list[_Node] = []
        self.by_name: dict[str, _Node] = {}
        self.cond: dict[str, tuple[_Node, list[str]]] = {}   # 88 name -> (parent, values)
        self.fd_records: dict[str, list[_Node]] = {}

    def parse(self, toks: list[Tok]) -> None:
        stack: list[_Node] = []
        current_fd = ""
        last: _Node | None = None
        for sent in _split_sentences(toks):
            head = sent[0]
            if head.kind == "word" and head.text in ("FD", "SD") and len(sent) > 1:
                current_fd = sent[1].text
                self.fd_records.setdefault(current_fd, [])
                stack = []
                continue
            if head.kind == "word" and len(sent) >= 2 and sent[1].text == "SECTION":
                if head.text != "FILE":
                    current_fd = ""
                stack = []
                continue
            if head.kind != "num" or not head.text.isdigit():
                continue
            level = int(head.text)
            if level == 88:
                if last is not None and len(sent) > 1:
                    vals = self._values(sent[2:])
                    last.cond_values.extend(v for v in vals if v not in last.cond_values)
                    last.cond_names[sent[1].text] = vals
                    self.cond[sent[1].text] = (last, vals)
                continue
            if level == 66 or level > 49 and level != 77:
                continue
            node = self._entry(level, sent)
            node.fd = current_fd
            if level in (1, 77):
                stack = [node]
                self.roots.append(node)
                if current_fd:
                    self.fd_records[current_fd].append(node)
            else:
                while stack and stack[-1].level >= level:
                    stack.pop()
                if stack:
                    node.parent = stack[-1]
                    stack[-1].children.append(node)
                else:
                    self.roots.append(node)
                stack.append(node)
            if node.name != "FILLER":
                self.by_name.setdefault(node.name, node)
            last = node
        for r in self.roots:
            self._inherit(r, "", None, False)
            self._size(r)

    _CLAUSE_WORDS = {"PIC", "USAGE", "VALUE", "VALUES", "OCCURS", "REDEFINES", "SIGN", "JUSTIFIED",
                     "JUST", "BLANK", "SYNCHRONIZED", "SYNC", "EXTERNAL", "GLOBAL", "INDEXED"}

    def _entry(self, level: int, sent: list[Tok]) -> _Node:
        i = 1
        name = "FILLER"
        if i < len(sent) and sent[i].kind == "word" and sent[i].text not in self._CLAUSE_WORDS \
                and sent[i].text not in _USAGES:
            name = sent[i].text
            i += 1
        node = _Node(level, name, line=sent[0].line)
        n = len(sent)
        while i < n:
            t = sent[i]
            w = t.text if t.kind == "word" else ""
            if w == "PIC" and i + 1 < n and sent[i + 1].kind == "pic":
                node.pic = sent[i + 1].text
                i += 2
            elif w == "REDEFINES" and i + 1 < n:
                node.redefines = sent[i + 1].text
                i += 2
            elif w in _USAGES:
                node.usage = _USAGES[w]
                i += 1
            elif w == "SIGN":
                i += 1
            elif w in ("LEADING", "TRAILING"):
                node.sign_leading = w == "LEADING"
                i += 1
            elif w == "SEPARATE":
                node.sign_separate = True
                i += 1
            elif w == "OCCURS" and i + 1 < n and sent[i + 1].kind == "num":
                occ = int(sent[i + 1].text)
                i += 2
                if i + 1 < n and sent[i].text == "TO" and sent[i + 1].kind == "num":
                    occ = int(sent[i + 1].text)   # OCCURS a TO b: use the maximum
                    i += 2
                node.occurs = max(1, occ)
            elif w in ("VALUE", "VALUES"):
                vals = self._values(sent[i + 1:])
                node.values = vals[:1]
                break
            else:
                i += 1
        return node

    @staticmethod
    def _values(toks: list[Tok]) -> list[str]:
        vals: list[str] = []
        sign = ""
        for t in toks:
            if t.kind == "op" and t.text in "+-":
                sign = t.text if t.text == "-" else ""
                continue
            lit = _literal_text(t)
            if lit is not None:
                vals.append(sign + lit if t.kind == "num" else lit)
            sign = ""
        return vals

    def _inherit(self, node: _Node, usage: str, lead: bool | None, sep: bool) -> None:
        node.usage = node.usage or usage
        if node.sign_leading is None:
            node.sign_leading = lead
            node.sign_separate = node.sign_separate or sep
        for c in node.children:
            self._inherit(c, node.usage, node.sign_leading, node.sign_separate)

    def _size(self, node: _Node) -> int:
        if node.children:
            total = 0
            for c in node.children:
                s = self._size(c) * c.occurs
                if not c.redefines:
                    total += s
            node.size = total
        elif node.pic:
            info = analyze_pic(node.pic)
            size = info["length"]
            if info["category"] == "numeric":
                if (node.usage or "DISPLAY") == "DISPLAY":
                    size += 1 if (info["signed"] and node.sign_separate) else 0
                else:
                    size = _usage_size(node.usage, info["digits"], size)
            node.size = size
        else:
            node.size = 0
        return node.size

    def table_keys(self, cap: int = 64) -> list[str]:
        """Keys of lookup tables built the classic way: a group of FILLERs with
        VALUE clauses, redefined by a group with an OCCURS element.  The key is
        taken to be the first elementary item of the element."""
        keys: list[str] = []
        for r in self.roots:
            base = self.by_name.get(r.redefines) if r.redefines else None
            if base is None or not base.children or not r.children:
                continue
            blob = ""
            for c in base.children:
                if c.children or c.redefines:
                    continue
                v = c.values[0] if c.values else ""
                blob += v[:c.size].ljust(c.size)
            elem = next((c for c in r.children if c.occurs > 1), None)
            if elem is None or elem.size <= 0 or not blob.strip():
                continue
            first = elem
            while first.children:
                first = first.children[0]
            if first.size <= 0 or first.size > 30:
                continue
            for k in range(0, min(len(blob), elem.size * elem.occurs), elem.size):
                key = blob[k:k + first.size]
                if key.strip() and key not in keys and len(keys) < cap:
                    keys.append(key)
        return keys

    # -- layouts ------------------------------------------------------------
    def _leaf(self, node: _Node, name: str, offset: int) -> FieldSpec:
        info = analyze_pic(node.pic) if node.pic else {
            "category": "alphanumeric", "digits": 0, "scale": 0, "signed": False}
        usage = node.usage or "DISPLAY"
        cat = info["category"]
        if cat == "numeric" and usage != "DISPLAY":
            cat = "binary"
        return FieldSpec(
            name=name, offset=offset, length=node.size, category=cat, pic=node.pic,
            digits=info["digits"], scale=info["scale"], signed=info["signed"],
            sign_leading=bool(node.sign_leading), sign_separate=node.sign_separate and info["signed"],
            usage=usage, filler=node.name == "FILLER", literals=list(node.cond_values))

    def _redefiners(self, node: _Node) -> list[_Node]:
        if node.name == "FILLER":
            return []
        siblings = node.parent.children if node.parent is not None else self.roots
        return [r for r in siblings if r.redefines == node.name]

    def _flatten(self, node: _Node, offset: int, suffix: str, out: list[FieldSpec]) -> int:
        """Append the leaves of one occurrence of ``node``; returns its size."""
        if not node.children:
            if node.size <= 0 or len(out) >= MAX_LEAVES:
                return node.size
            # "PIC X(n)" redefined by a structure or by a number is the usual way to
            # validate raw input: generate for the more detailed view.
            is_text = not node.pic or analyze_pic(node.pic)["category"] in ("alphanumeric", "alphabetic")
            if is_text:
                for r in self._redefiners(node):
                    if r.children and 0 < r.size <= node.size:
                        before = len(out)
                        self._flatten(r, offset, suffix, out)
                        if len(out) > before:
                            if r.size < node.size:
                                out.append(FieldSpec("FILLER", offset + r.size, node.size - r.size,
                                                     filler=True, pic=f"X({node.size - r.size})"))
                            return node.size
                for r in self._redefiners(node):
                    if not r.children and r.pic and r.size == node.size \
                            and analyze_pic(r.pic)["category"] == "numeric":
                        leaf = self._leaf(r, node.name + suffix, offset)
                        leaf.aliases = [r.name]
                        leaf.also_text = True
                        leaf.literals = list(node.cond_values) + [v for v in leaf.literals
                                                                  if v not in node.cond_values]
                        out.append(leaf)
                        return node.size
            out.append(self._leaf(node, node.name + suffix, offset))
            return node.size
        pos = offset
        for c in node.children:
            if c.redefines:
                continue
            for k in range(c.occurs):
                if len(out) >= MAX_LEAVES:
                    break
                sfx = suffix + (f"({k + 1})" if c.occurs > 1 else "")
                self._flatten(c, pos + k * c.size, sfx, out)
            pos += c.size * c.occurs
        return node.size

    def layout(self, name: str) -> RecordLayout | None:
        node = self.by_name.get(name)
        if node is None:
            return None
        return self.layout_of(node)

    def layout_of(self, node: _Node) -> RecordLayout:
        fields: list[FieldSpec] = []
        self._flatten(node, 0, "", fields)
        if not fields or node.size <= 0:
            return unknown_layout(node.name)
        covered = fields[-1].offset + fields[-1].length
        if covered < node.size:   # leaves were capped: keep the byte length honest
            fields.append(FieldSpec("FILLER", covered, node.size - covered, filler=True,
                                    pic=f"X({node.size - covered})"))
        lits = list(node.cond_values) if node.children else []
        is_group = bool(node.children) or len(fields) > 1 or fields[0].also_text
        aliases = [r.name for r in self._redefiners(node)]
        return RecordLayout(node.name, node.size, fields, is_group=is_group, literals=lits,
                            aliases=aliases)


def unknown_layout(name: str, length: int = DEFAULT_LINE) -> RecordLayout:
    return RecordLayout(name, length, [FieldSpec(name, 0, length, pic=f"X({length})")],
                        is_group=False, known=False)


# --------------------------------------------------------------------------
# PROCEDURE DIVISION
# --------------------------------------------------------------------------
_VERBS = {
    "ACCEPT", "ADD", "CALL", "CLOSE", "COMPUTE", "CONTINUE", "DELETE", "DISPLAY", "DIVIDE",
    "EVALUATE", "EXIT", "GO", "GOBACK", "IF", "INITIALIZE", "INSPECT", "MOVE", "MULTIPLY",
    "OPEN", "PERFORM", "READ", "REWRITE", "SEARCH", "SET", "SORT", "STOP", "STRING",
    "SUBTRACT", "UNSTRING", "WRITE", "ELSE", "WHEN", "END-IF", "END-PERFORM", "END-EVALUATE",
    "END-READ", "END-WRITE", "END-COMPUTE", "END-ADD", "END-SUBTRACT", "END-MULTIPLY",
    "END-DIVIDE", "END-STRING", "END-UNSTRING", "END-SEARCH", "END-CALL", "NEXT", "THEN",
    "RETURN", "RELEASE", "MERGE", "ALTER", "CANCEL", "START", "INITIATE", "GENERATE",
}
_NONDET_SOURCES = {"DATE", "DAY", "TIME", "DAY-OF-WEEK", "YYYYMMDD", "YYYYDDD", "COMMAND-LINE",
                   "ARGUMENT-VALUE", "ARGUMENT-NUMBER", "ENVIRONMENT", "ENVIRONMENT-VALUE",
                   "ENVIRONMENT-NAME", "ESCAPE", "EXCEPTION", "USER", "CRT", "LINES", "COLUMNS"}
_RELOPS = {"=", "<", ">", "<=", ">=", "<>", "EQUAL", "EQUALS", "GREATER", "LESS"}


def _add(lst: list[str], value: str, cap: int = 200) -> None:
    if value not in lst and len(lst) < cap:
        lst.append(value)


class _Procedure:
    def __init__(self, toks: list[Tok], data: _DataDivision, spec: InputSpec,
                 select_names: set[str]) -> None:
        self.t = toks
        self.data = data
        self.spec = spec
        self.select_names = select_names
        self.field_literals: dict[str, list[str]] = {}
        self.until_pairs: list[tuple[str, str]] = []
        self.weak_pairs: list[tuple[str, str]] = []
        self.opened_input: set[str] = set()
        self.read_files: set[str] = set()
        self.accepts: list[tuple[str, int, str, bool]] = []   # target, line, paragraph, inline loop
        self.unstrings: list[tuple[str, str, list[str]]] = []  # source, delimiter, INTO targets
        self.read_into: dict[str, str] = {}                    # READ file INTO item
        self.numeric_tested: set[str] = set()                  # items tested with IS [NOT] NUMERIC

    # -- helpers ------------------------------------------------------------
    def _is_name(self, i: int) -> bool:
        return 0 <= i < len(self.t) and self.t[i].kind == "word"

    def _operand_left(self, i: int) -> tuple[str | None, str | None]:
        """Operand ending at token i: (identifier, literal)."""
        if i < 0:
            return None, None
        t = self.t[i]
        if t.kind == "op" and t.text == ")":      # subscript / reference modification
            depth = 0
            while i >= 0:
                if self.t[i].kind == "op" and self.t[i].text == ")":
                    depth += 1
                elif self.t[i].kind == "op" and self.t[i].text == "(":
                    depth -= 1
                    if depth == 0:
                        break
                i -= 1
            i -= 1
            if i < 0:
                return None, None
            t = self.t[i]
        if t.kind in ("str", "num"):
            return None, t.text
        if t.kind == "word":
            if t.text in _FIGURATIVE:
                return None, _FIGURATIVE[t.text]
            if t.text in self.data.by_name:
                return t.text, None
        return None, None

    def _operand_right(self, i: int) -> tuple[str | None, str | None, int]:
        """Operand starting at token i: (identifier, literal, next index)."""
        n = len(self.t)
        sign = ""
        if i < n and self.t[i].kind == "op" and self.t[i].text in "+-":
            sign = "-" if self.t[i].text == "-" else ""
            i += 1
        if i >= n:
            return None, None, i
        t = self.t[i]
        if t.kind == "num":
            return None, sign + t.text, i + 1
        if t.kind == "str":
            return None, t.text, i + 1
        if t.kind == "word":
            if t.text in _FIGURATIVE:
                return None, _FIGURATIVE[t.text], i + 1
            if t.text in self.data.by_name:
                return t.text, None, i + 1
        return None, None, i + 1

    def _note(self, ident: str | None, lit: str | None, in_until: bool) -> None:
        if lit is None:
            return
        is_num = bool(re.fullmatch(r"[+-]?\d+(\.\d+)?", lit))
        if ident:
            _add(self.field_literals.setdefault(ident, []), lit)
            (self.until_pairs if in_until else self.weak_pairs).append((ident, lit))
        if is_num and lit.strip("0.-+") != "" or lit in ("0",):
            _add(self.spec.numeric_literals, lit)
        elif not is_num and lit.strip():
            _add(self.spec.string_literals, lit)

    def _unstring(self, i: int) -> None:
        t = self.t
        n = len(t)
        src = t[i + 1].text
        delim = None
        targets: list[str] = []
        j = i + 2
        state = ""
        while j < n and t[j].kind != "dot":
            tok = t[j]
            w = tok.text if tok.kind == "word" else ""
            if w in ("END-UNSTRING", "ON", "NOT", "WITH", "TALLYING", "OVERFLOW") or (w in _VERBS):
                break
            if w == "DELIMITED":
                state = "delim"
            elif w == "INTO":
                state = "into"
            elif w in ("DELIMITER", "COUNT"):       # DELIMITER IN x / COUNT IN x
                j += 2 if (j + 1 < n and t[j + 1].text == "IN") else 1
            elif state == "delim" and delim is None:
                lit = _literal_text(tok)
                if lit is not None:
                    delim = lit
                elif w and w not in ("BY", "ALL", "OR") and w in self.data.by_name:
                    node = self.data.by_name[w]
                    if node.values:
                        delim = node.values[0]
            elif state == "into" and w and w in self.data.by_name:
                targets.append(w)
            j += 1
        if delim and targets:
            self.unstrings.append((src, delim, targets))

    # -- main scan ----------------------------------------------------------
    def scan(self) -> None:
        t = self.t
        n = len(t)
        # paragraph / section names: a word that starts a sentence and is
        # directly followed by a period (or by SECTION .)
        para_at: dict[int, str] = {}
        para_order: list[str] = []
        for i, tok in enumerate(t):
            if tok.kind != "word" or tok.text in _VERBS:
                continue
            if i > 0 and t[i - 1].kind != "dot":
                continue
            nxt = t[i + 1] if i + 1 < n else None
            if nxt is None:
                continue
            if nxt.kind == "dot" or (nxt.kind == "word" and nxt.text == "SECTION"):
                para_at[i] = tok.text
                para_order.append(tok.text)
        para_set = set(para_order)
        para_index = {p: k for k, p in enumerate(para_order)}

        loop_paras: set[str] = set()
        edges: dict[str, set[str]] = {}
        current = ""
        inline: list[bool] = []
        until_depth_end = -1       # tokens before this index belong to an UNTIL condition
        eval_subjects: list[list[str | None]] = []

        def para_range(a: str, b: str | None) -> list[str]:
            if b and a in para_index and b in para_index and para_index[b] >= para_index[a]:
                return para_order[para_index[a]:para_index[b] + 1]
            return [a]

        i = 0
        while i < n:
            tok = t[i]
            if i in para_at:
                current = para_at[i]
                inline = []
                i += 1
                continue
            in_until = i < until_depth_end
            if tok.kind == "word":
                w = tok.text
                if w == "ACCEPT" and self._is_name(i + 1):
                    target = t[i + 1].text
                    j = i + 2
                    if j < n and t[j].kind == "op" and t[j].text == "(":   # subscript
                        while j < n and not (t[j].kind == "op" and t[j].text == ")"):
                            j += 1
                        j += 1
                    src = ""
                    if j + 1 < n and t[j].kind == "word" and t[j].text == "FROM":
                        src = t[j + 1].text
                    if src in _NONDET_SOURCES:
                        self.spec.warnings.append(
                            f"line {tok.line}: ACCEPT {target} FROM {src} is not standard input "
                            "(non-deterministic or environment input; not generated)")
                    else:
                        self.accepts.append((target, tok.line, current, any(inline)))
                elif w == "PERFORM":
                    j = i + 1
                    nxt = t[j] if j < n else None
                    if nxt is not None and nxt.kind == "word" and nxt.text in para_set \
                            and nxt.text not in ("UNTIL", "VARYING", "WITH", "TEST", "FOREVER"):
                        a = nxt.text
                        b = None
                        j += 1
                        if j + 1 < n and t[j].kind == "word" and t[j].text in ("THRU", "THROUGH"):
                            b = t[j + 1].text
                            j += 2
                        looped = False
                        if j < n and t[j].kind == "word" and t[j].text in ("UNTIL", "VARYING", "WITH", "TEST", "FOREVER"):
                            looped = True
                        elif j + 1 < n and t[j + 1].kind == "word" and t[j + 1].text == "TIMES":
                            looped = True
                        targets = para_range(a, b)
                        if looped or any(inline):
                            loop_paras.update(targets)
                        edges.setdefault(current, set()).update(targets)
                    else:
                        looped = False
                        if nxt is not None and nxt.kind == "word" and nxt.text in ("UNTIL", "VARYING", "WITH", "TEST", "FOREVER"):
                            looped = True
                        elif j + 1 < n and t[j + 1].kind == "word" and t[j + 1].text == "TIMES":
                            looped = True
                        inline.append(looped)
                elif w == "END-PERFORM":
                    if inline:
                        inline.pop()
                elif w == "UNTIL":
                    j = i + 1
                    while j < n and not (t[j].kind == "dot" or (t[j].kind == "word" and t[j].text in _VERBS)):
                        j += 1
                    until_depth_end = j
                    in_until = True
                elif w == "GO" and i + 2 < n and t[i + 1].text == "TO" and t[i + 2].kind == "word":
                    dest = t[i + 2].text
                    if dest in para_index and current in para_index and para_index[dest] <= para_index[current]:
                        loop_paras.update(para_order[para_index[dest]:para_index[current] + 1])
                elif w == "OPEN":
                    j = i + 1
                    mode = ""
                    while j < n and t[j].kind == "word" and (t[j].text in ("INPUT", "OUTPUT", "EXTEND", "I-O")
                                                             or t[j].text in self.select_names):
                        if t[j].text in ("INPUT", "OUTPUT", "EXTEND", "I-O"):
                            mode = t[j].text
                        elif mode in ("INPUT", "I-O"):
                            self.opened_input.add(t[j].text)
                        j += 1
                elif w == "READ" and self._is_name(i + 1):
                    self.read_files.add(t[i + 1].text)
                    j = i + 2
                    while j < n and t[j].kind == "word" and t[j].text in ("NEXT", "RECORD"):
                        j += 1
                    if j + 1 < n and t[j].text == "INTO" and t[j + 1].kind == "word":
                        self.read_into[t[i + 1].text] = t[j + 1].text
                elif w == "UNSTRING" and self._is_name(i + 1):
                    self._unstring(i)
                elif w == "NUMERIC":
                    li = i - 1
                    while li >= 0 and t[li].kind == "word" and t[li].text in ("IS", "NOT"):
                        li -= 1
                    ident, _lit = self._operand_left(li)
                    if ident:
                        self.numeric_tested.add(ident)
                elif w == "EVALUATE":
                    subjects: list[str | None] = []
                    j = i + 1
                    expect = True
                    while j < n and not (t[j].kind == "word" and t[j].text in ("WHEN", "END-EVALUATE")) \
                            and t[j].kind != "dot":
                        if t[j].kind == "word" and t[j].text == "ALSO":
                            expect = True
                        elif expect:
                            subjects.append(t[j].text if t[j].kind == "word" and t[j].text in self.data.by_name else None)
                            expect = False
                        j += 1
                    eval_subjects.append(subjects)
                elif w == "END-EVALUATE":
                    if eval_subjects:
                        eval_subjects.pop()
                elif w == "WHEN" and eval_subjects:
                    subjects = eval_subjects[-1]
                    j = i + 1
                    k = 0
                    while j < n:
                        if t[j].kind == "word" and t[j].text == "NOT":
                            j += 1
                        ident, lit, j2 = self._operand_right(j)
                        if lit is None:
                            break
                        # a literal followed by a relational operator is a
                        # condition, not a WHEN value; leave it to the generic scan
                        if j2 < n and (t[j2].text in _RELOPS):
                            break
                        subj = subjects[k] if k < len(subjects) else None
                        self._note(subj, lit, False)
                        j = j2
                        if j + 1 < n and t[j].kind == "word" and t[j].text in ("THRU", "THROUGH"):
                            _, lit2, j = self._operand_right(j + 1)
                            self._note(subj, lit2, False)
                        if j < n and t[j].kind == "word" and t[j].text == "ALSO":
                            k += 1
                            j += 1
                            continue
                        break
                elif w in self.data.cond:
                    parent, vals = self.data.cond[w]
                    for v in vals:
                        (self.until_pairs if in_until else self.weak_pairs).append((parent.name, v))
            # relational conditions (symbols or words)
            if (tok.kind == "op" and tok.text in _RELOPS) or (tok.kind == "word" and tok.text in ("EQUAL", "EQUALS", "GREATER", "LESS")):
                li = i - 1
                while li >= 0 and t[li].kind == "word" and t[li].text in ("IS", "NOT"):
                    li -= 1
                ri = i + 1
                while ri < n and t[ri].kind == "word" and t[ri].text in ("THAN", "TO", "OR", "EQUAL"):
                    ri += 1
                if ri < n and t[ri].kind == "op" and t[ri].text == "=":   # "GREATER THAN OR ="
                    ri += 1
                l_id, l_lit = self._operand_left(li)
                r_id, r_lit, nxt_i = self._operand_right(ri)
                if l_id and r_lit is not None:
                    self._note(l_id, r_lit, in_until)
                elif r_id and l_lit is not None:
                    self._note(r_id, l_lit, in_until)
                else:
                    self._note(None, r_lit, in_until)
                    self._note(None, l_lit, in_until)
                # abbreviated combined conditions:  A = 1 OR 2 OR 3
                subj = l_id
                j = nxt_i
                while subj and j + 1 < n and t[j].kind == "word" and t[j].text in ("OR", "AND"):
                    k = j + 1
                    while k < n and t[k].kind == "word" and t[k].text == "NOT":
                        k += 1
                    if k < n and ((t[k].kind == "op" and t[k].text in _RELOPS)):
                        k += 1
                    _, lit, k2 = self._operand_right(k)
                    if lit is None or (k2 < n and t[k2].text in _RELOPS) or t[k].kind == "word" and t[k].text in self.data.by_name:
                        break
                    self._note(subj, lit, in_until)
                    j = k2
            i += 1

        # ACCEPTs inside looped paragraphs (transitively through PERFORM)
        changed = True
        while changed:
            changed = False
            for src, dsts in edges.items():
                if src in loop_paras:
                    new = dsts - loop_paras
                    if new:
                        loop_paras.update(new)
                        changed = True
        self.loop_paras = loop_paras


# --------------------------------------------------------------------------
# entry points
# --------------------------------------------------------------------------
def _find_division(toks: list[Tok], name: str) -> int:
    for i in range(len(toks) - 1):
        if toks[i].kind == "word" and toks[i].text == name and toks[i + 1].text == "DIVISION":
            return i
    return -1


def extract_input_spec_from_text(text: str) -> InputSpec:
    spec = InputSpec()
    try:
        toks = tokenize(text)
    except Exception as e:  # noqa: BLE001 - never fail, degrade
        spec.warnings.append(f"tokenizer failed ({e}); assuming one PIC X(80) line on stdin")
        spec.accepts.append(AcceptSpec("?", unknown_layout("?"), True))
        return spec
    for i, t in enumerate(toks):
        if t.kind == "word" and t.text == "PROGRAM-ID":
            j = i + 1
            while j < len(toks) and toks[j].kind == "dot":
                j += 1
            if j < len(toks):
                spec.program_id = toks[j].text
            break
    d0 = _find_division(toks, "DATA")
    p0 = _find_division(toks, "PROCEDURE")
    e0 = _find_division(toks, "ENVIRONMENT")
    if p0 < 0:
        p0 = len(toks)
        spec.warnings.append("no PROCEDURE DIVISION found")
    data = _DataDivision()
    if 0 <= d0 < p0:
        try:
            data.parse(toks[d0 + 2:p0])
        except Exception as e:  # noqa: BLE001
            spec.warnings.append(f"DATA DIVISION scan failed ({type(e).__name__}: {e})")

    # SELECT ... ASSIGN TO ...
    selects: dict[str, tuple[str, bool]] = {}
    env_end = d0 if d0 >= 0 else p0
    env = toks[e0:env_end] if 0 <= e0 < env_end else toks[:env_end]
    for i, t in enumerate(env):
        if t.kind == "word" and t.text == "SELECT" and i + 1 < len(env):
            j = i + 1
            if env[j].text == "OPTIONAL":
                j += 1
            sel = env[j].text
            fname, literal = sel, False
            k = j + 1
            while k < len(env) and env[k].kind != "dot" and env[k].text != "SELECT":
                if env[k].kind == "word" and env[k].text == "ASSIGN":
                    k += 1
                    while k < len(env) and env[k].kind == "word" and env[k].text in (
                            "TO", "USING", "DISK", "EXTERNAL", "DYNAMIC", "LINE", "DISPLAY", "PRINTER"):
                        k += 1
                    if k < len(env) and env[k].kind != "dot":
                        if env[k].kind == "str":
                            fname, literal = env[k].text, True
                        elif env[k].kind == "word":
                            node = data.by_name.get(env[k].text)
                            if node is not None and node.values:
                                fname, literal = node.values[0].rstrip(), True
                            else:
                                fname = env[k].text
                    break
                k += 1
            selects[sel] = (fname, literal)

    proc = _Procedure(toks[p0:], data, spec, set(selects))
    try:
        proc.scan()
    except Exception as e:  # noqa: BLE001
        spec.warnings.append(f"PROCEDURE DIVISION scan failed ({type(e).__name__}: {e})")
        proc.loop_paras = set()

    # ACCEPT layouts
    for target, line, para, inline_loop in proc.accepts:
        layout = data.layout(target)
        if layout is None:
            spec.warnings.append(f"line {line}: ACCEPT target {target} not found; assuming PIC X(80)")
            layout = unknown_layout(target)
        spec.accepts.append(AcceptSpec(target, layout, inline_loop or para in proc.loop_paras, line))

    # input files
    for sel, (fname, literal) in selects.items():
        is_input = sel in proc.opened_input or (sel in proc.read_files and sel not in proc.opened_input
                                                and not _opened_other(toks[p0:], sel))
        if not is_input:
            continue
        layouts = [data.layout_of(n) for n in data.fd_records.get(sel, [])]
        if not layouts:
            spec.warnings.append(f"file {sel}: no FD record found; assuming PIC X(80)")
            layouts = [unknown_layout(sel)]
        if not literal:
            spec.warnings.append(f"file {sel}: ASSIGN target is not a literal; using {fname!r} as the file name")
        spec.files.append(FileSpec(sel, fname, literal, layouts, max(l.length for l in layouts),
                                   sel in proc.opened_input))

    def all_layouts():
        for a in spec.accepts:
            yield a.layout
        for f in spec.files:
            yield from f.layouts

    # records taken apart by UNSTRING ... DELIMITED BY: fields are separated, not positional
    into_of = {item: fname for fname, item in proc.read_into.items()}
    for src, delim, targets in getattr(proc, "unstrings", []):
        for fs in spec.files:
            if into_of.get(src) == fs.select_name:
                for lay in fs.layouts:
                    _make_delimited(lay, delim, targets, data)
        for lay in all_layouts():
            if lay.name == src and lay.delimiter is None and len(lay.fields) == 1:
                _make_delimited(lay, delim, targets, data)

    # PIC X items the program validates with IS NUMERIC are numbers in disguise
    for layout in all_layouts():
        for f in layout.fields:
            if f.category == "alphanumeric" and not f.filler and 0 < f.length <= 18 \
                    and f.name.split("(")[0] in proc.numeric_tested:
                f.category = "numeric"
                f.digits = f.length
                f.also_text = True
    spec.table_keys = data.table_keys()

    # attach harvested literals to the fields of every layout

    for layout in all_layouts():
        for lit in [l for nm in [layout.name] + layout.aliases
                    for l in proc.field_literals.get(nm, [])]:
            if layout.is_group or layout.delimiter is not None:
                _add(layout.literals, lit)
            elif layout.fields:
                _add(layout.fields[0].literals, lit)
        for f in layout.fields:
            for base in [f.name.split("(")[0]] + f.aliases:
                for lit in proc.field_literals.get(base, []):
                    _add(f.literals, lit)
    for layout in all_layouts():
        for f in layout.fields:
            for lit in f.literals:
                if re.fullmatch(r"[+-]?\d+(\.\d+)?", lit):
                    _add(spec.numeric_literals, lit)
                elif lit.strip():
                    _add(spec.string_literals, lit)

    # terminators
    seen = set()
    for strong, pairs in ((True, proc.until_pairs), (False, proc.weak_pairs)):
        for ident, lit in pairs:
            for idx, a in enumerate(spec.accepts):
                fname = None
                if ident == a.layout.name or ident in a.layout.aliases:
                    whole = a.layout.is_group or a.layout.delimiter is not None
                    fname = "" if whole else a.layout.fields[0].name
                else:
                    for f in a.layout.fields:
                        if ident == f.name.split("(")[0] or ident in f.aliases:
                            fname = f.name
                            break
                if fname is None:
                    continue
                if not strong and (not lit.strip() or re.fullmatch(r"[+-]?\d+(\.\d+)?", lit)):
                    continue    # weak candidates: only non-blank string codes
                key = (idx, fname, lit)
                if key not in seen:
                    seen.add(key)
                    spec.terminators.append(Terminator(idx, fname, lit, strong))
    return spec


def _make_delimited(layout: RecordLayout, delim: str, targets: list[str], data: _DataDivision) -> None:
    fields: list[FieldSpec] = []
    for name in targets:
        node = data.by_name.get(name)
        if node is None or node.children or node.size <= 0:
            fields.append(FieldSpec(name, -1, 20, pic="X(20)"))
            continue
        leaf = data._leaf(node, name, -1)
        fields.append(leaf)
    if fields:
        layout.fields = fields
        layout.delimiter = delim
        layout.is_group = False


def _opened_other(toks: list[Tok], sel: str) -> bool:
    """True when ``sel`` appears in an OPEN OUTPUT/EXTEND list."""
    mode = ""
    in_open = False
    for t in toks:
        if t.kind == "word" and t.text == "OPEN":
            in_open, mode = True, ""
        elif in_open and t.kind == "word" and t.text in ("INPUT", "OUTPUT", "EXTEND", "I-O"):
            mode = t.text
        elif in_open and t.kind == "word" and t.text == sel:
            if mode in ("OUTPUT", "EXTEND"):
                return True
        elif in_open and (t.kind == "dot" or (t.kind == "word" and t.text in _VERBS)):
            in_open = False
    return False


def extract_input_spec(source_path: str | os.PathLike) -> InputSpec:
    """Scan a COBOL source file.  Never raises for unknown syntax."""
    with open(source_path, "rb") as fh:
        text = fh.read().decode("latin-1")   # sources are ASCII; never fail on stray bytes
    return extract_input_spec_from_text(text)
