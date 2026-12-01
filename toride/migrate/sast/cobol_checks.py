"""Pattern-based weakness checks for COBOL source (stdlib only).

There is no widely available open-source SAST for COBOL, so the "before" side of the SAST diff
is produced here. This is a *pattern* scanner, not a compiler front end: it understands fixed /
free source format, comment and continuation lines, data items (level, name, VALUE, OCCURS) and
statement boundaries, plus a small flow-insensitive taint set seeded by ACCEPT. That is enough
to recognise the listed patterns; it proves nothing about code that matches no pattern.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ._names import is_money_name, is_placeholder_secret, is_sensitive_name
from .model import Rule, SastFinding

TOOL = "toride-cobol"

RULES: dict[str, Rule] = {r.id: r for r in [
    Rule("COB-CRED-001", "CWE-798", "high",
         "パスワード・鍵らしい名前の項目に、リテラルの値が書かれている（VALUE / MOVE / 比較）"),
    Rule("COB-CMD-001", "CWE-78", "high",
         "CALL \"SYSTEM\" などのコマンド実行に、リテラルでない引数を渡している"),
    Rule("COB-CMD-002", "CWE-78", "low",
         "CALL \"SYSTEM\" などで固定のコマンドを実行している"),
    Rule("COB-PATH-001", "CWE-22", "medium",
         "外からの入力（ACCEPT / READ）で作った名前のファイルを開いている（ASSIGN が動的）"),
    Rule("COB-SQL-001", "CWE-89", "high",
         "EXEC SQL の EXECUTE IMMEDIATE / PREPARE に、実行時に組み立てた文を渡している"),
    Rule("COB-SQL-002", "CWE-89", "high",
         "STRING で、入力を含む SQL 文を組み立てている"),
    Rule("COB-LOG-001", "CWE-532", "medium",
         "パスワード・鍵らしい名前の項目を DISPLAY している"),
    Rule("COB-ARITH-001", "CWE-190", "info",
         "金額らしい項目の計算に ON SIZE ERROR がない（桁あふれが黙って切り捨てられる）"),
    Rule("COB-IDX-001", "CWE-129", "info",
         "外からの入力（ACCEPT / READ）の値を、範囲を確かめずに添字に使っている"),
]}

COBOL_EXTENSIONS = (".cob", ".cbl", ".cobol", ".cpy")

_SYSTEM_PROGRAMS = {"SYSTEM", "C$SYSTEM", "CBL_EXEC", "CBL_SYSTEM", "C$RUN", "CBL_EXEC_COMMAND"}
_NOT_INPUT_SOURCES = {"DATE", "DAY", "TIME", "DAY-OF-WEEK", "YYYYMMDD", "YYYYDDD"}
_ASSIGN_DEVICES = {"DISK", "PRINTER", "KEYBOARD", "DISPLAY", "RANDOM", "LINE", "ADVANCING",
                   "SEQUENTIAL", "TAPE", "PRINT", "CONSOLE", "SYSIN", "SYSOUT"}
_VERBS = {
    "ACCEPT", "ADD", "ALTER", "CALL", "CANCEL", "CLOSE", "COMPUTE", "CONTINUE", "DELETE", "DISPLAY",
    "DIVIDE", "EVALUATE", "EXIT", "GO", "GOBACK", "IF", "INITIALIZE", "INSPECT", "MERGE", "MOVE",
    "MULTIPLY", "OPEN", "PERFORM", "READ", "RELEASE", "RETURN", "REWRITE", "SEARCH", "SET", "SORT",
    "START", "STOP", "STRING", "SUBTRACT", "UNSTRING", "WRITE", "ELSE", "WHEN", "THEN", "EXEC",
}
_SCOPE_ENDS = {"END-" + v for v in (
    "IF", "PERFORM", "EVALUATE", "READ", "WRITE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "COMPUTE",
    "STRING", "UNSTRING", "CALL", "SEARCH", "ACCEPT", "DISPLAY", "START", "DELETE", "REWRITE", "RETURN")}
_ARITH = {"ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "COMPUTE"}
_RELATIONAL = {"<", ">", "LESS", "GREATER", "<=", ">="}
_SQL_TEXT = re.compile(r"(?is)\b(select\b.*\bfrom|insert\s+into|update\b.*\bset|delete\s+from|where)\b")


# --------------------------------------------------------------------------------------------
# source format: comment lines, continuation, columns
# --------------------------------------------------------------------------------------------
def _strip_inline_comment(text: str) -> str:
    """Remove a trailing ``*>`` comment unless it is inside a literal."""
    quote = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "*" and text[i + 1:i + 2] == ">":
            return text[:i]
        i += 1
    return text


def _open_quote(text: str) -> str:
    """The quote character of a literal left unterminated on this line ('' if none)."""
    quote = ""
    for ch in text:
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
    return quote


def is_fixed_format(lines: list[str]) -> bool:
    code = [ln for ln in lines if ln.strip()]
    if not code:
        return True
    for ln in code[:50]:
        if re.search(r"(?i)>>\s*SOURCE\s+(FORMAT\s+)?(IS\s+)?FREE", ln):
            return False
    ok = 0
    for ln in code:
        if len(ln.rstrip()) <= 6 or ln[6] in " *-/dD$":
            ok += 1
        if re.match(r"(?i)\s{0,5}(IDENTIFICATION|ID)\s+DIVISION", ln):
            return False
    return ok >= 0.9 * len(code)


def logical_lines(source: str) -> list[tuple[int, str]]:
    """(1-based line number, code text) with comment lines dropped and continuation lines joined
    onto the line they continue (which keeps the first line's number)."""
    raw = [ln.expandtabs(8).rstrip("\r\n") for ln in source.splitlines()]
    fixed = is_fixed_format(raw)
    out: list[tuple[int, str]] = []
    for no, ln in enumerate(raw, 1):
        if fixed:
            if len(ln) <= 6:
                continue
            indicator, text = ln[6], ln[7:72]
            if indicator in "*/$":
                continue
            text = _strip_inline_comment(text).rstrip()
            if indicator == "-" and out:
                prev_no, prev = out[-1]
                cont = text.lstrip()
                quote = _open_quote(prev)
                if quote and cont[:1] == quote:
                    out[-1] = (prev_no, prev + cont[1:])      # literal continued
                elif quote:
                    out[-1] = (prev_no, prev + cont)
                else:
                    out[-1] = (prev_no, prev + cont)          # word continued
                continue
        else:
            text = _strip_inline_comment(ln).rstrip()
            if text.lstrip().startswith("*"):
                continue
        if text.strip():
            out.append((no, text))
    return out


# --------------------------------------------------------------------------------------------
# tokens
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Tok:
    kind: str    # word | str | dot | sym
    text: str    # words upper-cased; literals without quotes
    line: int


_TOKEN = re.compile(
    r"""(?P<str>[XxNnZzHh]?"(?:[^"]|"")*"|[XxNnZzHh]?'(?:[^']|'')*')
      | (?P<num>[+-]?\d+(?:[.,]\d+)+)
      | (?P<word>[A-Za-z0-9][A-Za-z0-9_$#@-]*)
      | (?P<dot>\.(?=\s|$))
      | (?P<sym><=|>=|\*\*|[():=<>+\-*/])
    """, re.X)


def tokenize(source: str) -> list[Tok]:
    toks: list[Tok] = []
    for no, text in logical_lines(source):
        for m in _TOKEN.finditer(text):
            if m.group("str") is not None:
                lit = m.group("str")
                lit = lit[lit.index(lit[-1]) + 1:-1]
                toks.append(Tok("str", lit, no))
            elif m.group("num") is not None:
                toks.append(Tok("word", m.group("num"), no))
            elif m.group("word") is not None:
                toks.append(Tok("word", m.group("word").upper().rstrip("-"), no))
            elif m.group("dot") is not None:
                toks.append(Tok("dot", ".", no))
            else:
                toks.append(Tok("sym", m.group("sym"), no))
    return toks


# --------------------------------------------------------------------------------------------
# data items and statements
# --------------------------------------------------------------------------------------------
@dataclass
class DataItem:
    name: str
    level: int
    line: int
    value: str | None = None          # VALUE literal (None when absent or figurative / numeric)
    occurs: bool = False
    fd: str = ""                      # file whose record area this 01 item is ('' otherwise)
    parent: "DataItem | None" = None
    children: list["DataItem"] = field(default_factory=list)

    def ancestors(self):
        p = self.parent
        while p is not None:
            yield p
            p = p.parent

    def descendants(self):
        for c in self.children:
            yield c
            yield from c.descendants()


@dataclass
class Program:
    items: dict[str, DataItem]
    selects: list[tuple[str, Tok | None, int]]     # (file name, ASSIGN target token, line)
    statements: list[list[Tok]]


def _split_procedure(toks: list[Tok]) -> tuple[list[Tok], list[Tok]]:
    for i in range(len(toks) - 1):
        if toks[i].text == "PROCEDURE" and toks[i + 1].text == "DIVISION" and toks[i].kind == "word":
            return toks[:i], toks[i:]
    return toks, []


def _sentences(toks: list[Tok]) -> list[list[Tok]]:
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


def _statements(toks: list[Tok]) -> list[list[Tok]]:
    out: list[list[Tok]] = []
    cur: list[Tok] = []
    in_exec = False
    for t in toks:
        if in_exec:
            cur.append(t)
            if t.kind == "word" and t.text == "END-EXEC":
                out.append(cur)
                cur, in_exec = [], False
            continue
        boundary = t.kind == "dot" or (t.kind == "word" and (t.text in _VERBS or t.text in _SCOPE_ENDS))
        if boundary:
            if cur:
                out.append(cur)
            cur = []
            if t.kind == "dot" or t.text in _SCOPE_ENDS:
                continue
            if t.text == "EXEC":
                in_exec = True
        cur.append(t)
    if cur:
        out.append(cur)
    return out


def parse(source: str) -> Program:
    data_toks, proc_toks = _split_procedure(tokenize(source))
    items: dict[str, DataItem] = {}
    selects: list[tuple[str, Tok | None, int]] = []
    stack: list[DataItem] = []
    current_fd = ""
    for sent in _sentences(data_toks):
        head = sent[0]
        if head.kind == "word" and head.text in ("FD", "SD") and len(sent) > 1:
            current_fd = sent[1].text
            continue
        if head.kind == "word" and len(sent) > 1 and sent[1].text in ("SECTION", "DIVISION"):
            current_fd = ""
            continue
        if head.kind == "word" and head.text == "SELECT":
            # one sentence may hold only this SELECT; clauses are in any order
            words = [t for t in sent[1:] if not (t.kind == "word" and t.text == "OPTIONAL")]
            fname = words[0].text if words else ""
            target: Tok | None = None
            for i, t in enumerate(sent):
                if t.kind == "word" and t.text == "ASSIGN":
                    j = i + 1
                    while j < len(sent) and sent[j].kind == "word" and sent[j].text in (
                            "TO", "USING", "DYNAMIC", "EXTERNAL", "VARYING", *_ASSIGN_DEVICES):
                        j += 1
                    if j < len(sent) and sent[j].kind in ("word", "str"):
                        target = sent[j]
                    break
            selects.append((fname, target, head.line))
            continue
        if head.kind == "word" and head.text.isdigit() and len(sent) >= 1:
            level = int(head.text)
            if not (1 <= level <= 49 or level in (66, 77, 78, 88)):
                continue
            name = "FILLER"
            if len(sent) > 1 and sent[1].kind == "word" and sent[1].text not in (
                    "PIC", "PICTURE", "VALUE", "VALUES", "USAGE", "OCCURS", "REDEFINES", "COMP", "BINARY"):
                name = sent[1].text
            item = DataItem(name=name, level=level, line=head.line)
            for i, t in enumerate(sent):
                if t.kind == "word" and t.text in ("VALUE", "VALUES"):
                    j = i + 1
                    while j < len(sent) and sent[j].kind == "word" and sent[j].text in ("IS", "ARE", "ALL"):
                        j += 1
                    if j < len(sent) and sent[j].kind == "str":
                        item.value = sent[j].text
                elif t.kind == "word" and t.text == "OCCURS":
                    item.occurs = True
            if level in (1, 77, 78):
                item.fd = current_fd if level == 1 else ""
                stack = [item]
            elif level in (66, 88):
                item.parent = stack[-1] if stack else None
            else:
                while stack and stack[-1].level >= level:
                    stack.pop()
                if stack:
                    item.parent = stack[-1]
                    stack[-1].children.append(item)
                stack.append(item)
            if name != "FILLER":
                items.setdefault(name, item)
            items.setdefault(f"@{head.line}:{name}", item)       # every entry, incl. FILLER
    return Program(items=items, selects=selects, statements=_statements(proc_toks[2:]))


# --------------------------------------------------------------------------------------------
# taint: which data items hold outside input - ACCEPT, READ (flow-insensitive, to a fixpoint)
# --------------------------------------------------------------------------------------------
class _Taint:
    def __init__(self, prog: Program) -> None:
        self.prog = prog
        self.names: set[str] = set()

    def add(self, name: str) -> bool:
        if name in self.prog.items and name not in self.names:
            self.names.add(name)
            return True
        return False

    def has(self, name: str) -> bool:
        if name in self.names:
            return True
        item = self.prog.items.get(name)
        if item is None:
            return False
        if any(a.name in self.names for a in item.ancestors()):
            return True
        return any(d.name in self.names for d in item.descendants())


def _data_words(prog: Program, toks: list[Tok]) -> list[str]:
    return [t.text for t in toks if t.kind == "word" and t.text in prog.items]


def _split_at(toks: list[Tok], *keywords: str) -> tuple[list[Tok], list[Tok]]:
    for i, t in enumerate(toks):
        if t.kind == "word" and t.text in keywords:
            return toks[:i], toks[i + 1:]
        if t.kind == "sym" and t.text in keywords:
            return toks[:i], toks[i + 1:]
    return toks, []


def _flows(prog: Program, st: list[Tok]) -> tuple[list[str], list[str]]:
    """(sources, targets) of a data-moving statement."""
    verb = st[0].text
    body = st[1:]
    if verb == "MOVE":
        src, dst = _split_at(body, "TO")
    elif verb == "STRING":
        src, dst = _split_at(body, "INTO")
        dst, _ = _split_at(dst, "WITH", "POINTER", "ON", "NOT")
    elif verb == "UNSTRING":
        src, dst = _split_at(body, "INTO")
        src, _ = _split_at(src, "DELIMITED")
    elif verb == "COMPUTE":
        dst, src = _split_at(body, "=")
    else:
        return [], []
    return _data_words(prog, src), _data_words(prog, dst)


def compute_taint(prog: Program) -> _Taint:
    taint = _Taint(prog)
    for st in prog.statements:
        if st[0].text == "ACCEPT" and len(st) > 1 and st[1].kind == "word":
            after_from = [t.text for i, t in enumerate(st) if i > 2 and st[i - 1].text == "FROM"]
            if after_from and after_from[0] in _NOT_INPUT_SOURCES:
                continue
            taint.add(st[1].text)
        elif st[0].text == "READ" and len(st) > 1:
            # a record read from a file is outside input as well
            for item in prog.items.values():
                if item.fd and item.fd == st[1].text:
                    taint.add(item.name)
            _, into = _split_at(st[1:], "INTO")
            for name in _data_words(prog, into[:1]):
                taint.add(name)
    changed = True
    while changed:
        changed = False
        for st in prog.statements:
            src, dst = _flows(prog, st)
            if any(taint.has(s) for s in src):
                for d in dst:
                    changed |= taint.add(d)
    return taint


# --------------------------------------------------------------------------------------------
# the checks
# --------------------------------------------------------------------------------------------
def _is_credential_literal(value: str | None) -> bool:
    return value is not None and not is_placeholder_secret(value)


def scan_source(source: str, filename: str = "<cobol>") -> list[SastFinding]:
    """Run every COBOL rule on one program text."""
    src_lines = source.splitlines()

    def snip(line: int) -> str:
        if 1 <= line <= len(src_lines):
            text = src_lines[line - 1]
            return (text[6:72] if is_fixed and len(text) > 7 else text).strip()
        return ""

    is_fixed = is_fixed_format([ln.expandtabs(8) for ln in src_lines])
    prog = parse(source)
    taint = compute_taint(prog)
    out: list[SastFinding] = []
    seen: set[tuple[str, int]] = set()

    def emit(rule_id: str, line: int, detail: str = "", severity: str | None = None) -> None:
        if (rule_id, line) in seen:
            return
        seen.add((rule_id, line))
        out.append(RULES[rule_id].finding(TOOL, filename, line, snip(line), detail, severity))

    # -- hardcoded credentials: VALUE clauses ------------------------------------------------
    for key, item in prog.items.items():
        if not key.startswith("@") or not _is_credential_literal(item.value):
            continue
        named = is_sensitive_name(item.name)
        if item.level == 88 and item.parent is not None:
            named = named or is_sensitive_name(item.parent.name)
        if named:
            emit("COB-CRED-001", item.line, f"{item.name} の VALUE")

    # -- which host variables / data items are built by STRING from non-literals --------------
    built_by_string: set[str] = set()
    for st in prog.statements:
        if st[0].text == "STRING":
            src, dst = _flows(prog, st)
            if src:
                built_by_string.update(dst)

    dynamic_files: dict[str, str] = {}
    for fname, target, _line in prog.selects:
        if target is not None and target.kind == "word" and target.text in prog.items:
            dynamic_files[fname] = target.text
    for fname, target, line in prog.selects:
        var = dynamic_files.get(fname)
        if var and taint.has(var) and not any(
                st[0].text == "OPEN" and any(t.text == fname for t in st[1:]) for st in prog.statements):
            emit("COB-PATH-001", line, f"{fname} の ASSIGN 先 {var} が入力に由来")

    range_checked: set[str] = set()
    for st in prog.statements:
        if st[0].text in ("IF", "EVALUATE", "WHEN", "PERFORM", "SEARCH") and any(
                (t.kind == "sym" and t.text in _RELATIONAL) or (t.kind == "word" and t.text in _RELATIONAL)
                for t in st):
            range_checked.update(_data_words(prog, st))

    for st in prog.statements:
        verb, line = st[0].text, st[0].line

        if verb == "CALL" and len(st) > 1 and st[1].kind == "str" and st[1].text.upper() in _SYSTEM_PROGRAMS:
            _, args = _split_at(st[1:], "USING")
            args, _ = _split_at(args, "RETURNING", "GIVING", "ON", "NOT")
            vars_ = _data_words(prog, args)
            if vars_:
                tainted = [v for v in vars_ if taint.has(v)]
                emit("COB-CMD-001", line,
                     f"{tainted[0]} は入力に由来" if tainted else f"{vars_[0]} はリテラルではない",
                     "high" if tainted else "medium")
            else:
                emit("COB-CMD-002", line)

        elif verb == "OPEN":
            for t in st[1:]:
                var = dynamic_files.get(t.text) if t.kind == "word" else None
                if var and taint.has(var):
                    emit("COB-PATH-001", line, f"{t.text} の ASSIGN 先 {var} が入力に由来")

        elif verb == "EXEC" and len(st) > 1 and st[1].text == "SQL":
            words = [t.text for t in st]
            host: Tok | None = None
            for i, t in enumerate(st):
                dynamic = (t.text == "IMMEDIATE" and i > 0 and st[i - 1].text == "EXECUTE") or (
                    t.text == "FROM" and "PREPARE" in words[:i])
                if dynamic:
                    j = i + 1
                    while j < len(st) and st[j].kind == "sym":
                        j += 1
                    if j < len(st) and st[j].kind == "word":
                        host = st[j]
                    break
            if host is not None:
                risky = taint.has(host.text) or host.text in built_by_string
                emit("COB-SQL-001", line,
                     f"{host.text} は入力または STRING で組み立てた文" if risky else f"{host.text} は実行時の文",
                     "high" if risky else "medium")

        elif verb == "STRING":
            src_toks, _ = _split_at(st[1:], "INTO")
            if any(t.kind == "str" and _SQL_TEXT.search(t.text) for t in src_toks):
                tainted = [v for v in _data_words(prog, src_toks) if taint.has(v)]
                if tainted:
                    emit("COB-SQL-002", line, f"{tainted[0]} は入力に由来")

        elif verb == "DISPLAY":
            body, _ = _split_at(st[1:], "UPON", "WITH", "NO")
            for t in body:
                if t.kind == "word" and is_sensitive_name(t.text):
                    emit("COB-LOG-001", line, t.text)
                    break

        elif verb == "MOVE":
            src_toks, dst_toks = _split_at(st[1:], "TO")
            if len(src_toks) == 1 and src_toks[0].kind == "str" and _is_credential_literal(src_toks[0].text):
                for t in dst_toks:
                    if t.kind == "word" and is_sensitive_name(t.text):
                        emit("COB-CRED-001", line, f"{t.text} へのリテラルの MOVE")
                        break

        elif verb in _ARITH:
            has_size_error = any(t.text == "SIZE" and i + 1 < len(st) and st[i + 1].text == "ERROR"
                                 for i, t in enumerate(st))
            if not has_size_error:
                body = st[1:]
                if verb == "COMPUTE":
                    recv, _ = _split_at(body, "=")
                else:
                    _, giving = _split_at(body, "GIVING")
                    if giving:
                        recv = giving
                    else:
                        _, recv = _split_at(body, {"ADD": "TO", "SUBTRACT": "FROM",
                                                   "MULTIPLY": "BY", "DIVIDE": "INTO"}[verb])
                money = [t.text for t in recv if t.kind == "word" and t.text in prog.items
                         and is_money_name(t.text)]
                if money:
                    emit("COB-ARITH-001", line, money[0])

        if verb in ("IF", "WHEN", "EVALUATE", "PERFORM"):
            # comparison of a credential-named item with a literal
            for i, t in enumerate(st):
                if t.kind != "word" or not is_sensitive_name(t.text):
                    continue
                j = i + 1
                while j < len(st) and (st[j].text in ("IS", "NOT", "EQUAL", "EQUALS", "TO", "=")):
                    j += 1
                if j > i + 1 and j < len(st) and st[j].kind == "str" and _is_credential_literal(st[j].text):
                    emit("COB-CRED-001", st[j].line, f"{t.text} とリテラルの比較")

        # -- ACCEPTed value used as a subscript ------------------------------------------------
        for i, t in enumerate(st[:-2]):
            if t.kind != "word" or st[i + 1].text != "(":
                continue
            table = prog.items.get(t.text)
            if table is None or not (table.occurs or any(a.occurs for a in table.ancestors())):
                continue
            depth, j, inner = 1, i + 2, []
            while j < len(st) and depth:
                if st[j].text == "(":
                    depth += 1
                elif st[j].text == ")":
                    depth -= 1
                if depth:
                    inner.append(st[j])
                j += 1
            if any(x.text == ":" for x in inner):
                continue
            for x in inner:
                if x.kind == "word" and x.text in prog.items and taint.has(x.text) \
                        and x.text not in range_checked:
                    emit("COB-IDX-001", t.line, f"{t.text}({x.text})")

    return sorted(out, key=lambda f: (f.line, f.rule_id))


def scan_file(path: str) -> list[SastFinding]:
    with open(path, "rb") as fh:
        source = fh.read().decode("latin-1")      # bytes are opaque (SJIS data in literals is fine)
    return scan_source(source, path)
