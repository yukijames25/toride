"""COBOL parser + semantic analysis -> IR (see docs/IR.md).

Public API: :func:`parse_file`, :func:`parse_source`.
"""
from __future__ import annotations

from typing import Optional

from . import ir, picture
from .errors import ParseError, UnsupportedFeature
from .lexer import DOT, EOF, NUM, OP, PIC, STR, WORD, Token, tokenize

SUPPORTED_VERBS = {
    "ACCEPT", "ADD", "CLOSE", "COMPUTE", "CONTINUE", "DISPLAY", "DIVIDE", "EVALUATE",
    "EXIT", "GO", "GOBACK", "IF", "INITIALIZE", "INSPECT", "MOVE", "MULTIPLY", "NEXT",
    "OPEN", "PERFORM", "READ", "SEARCH", "SET", "STOP", "STRING", "SUBTRACT",
    "UNSTRING", "WRITE",
}
UNSUPPORTED_VERBS = {
    "CALL", "SORT", "MERGE", "ALTER", "REWRITE", "DELETE", "START", "RELEASE",
    "RETURN", "CANCEL", "INITIATE", "GENERATE", "TERMINATE", "ENTRY", "USE", "COPY",
    "REPLACE", "ALLOCATE", "FREE", "INVOKE", "RAISE", "UNLOCK", "COMMIT", "ROLLBACK",
    "TRANSFORM", "EXAMINE", "EXHIBIT", "READY", "RESET", "SUPPRESS", "VALIDATE",
    "JSON", "XML",
}
VERBS = SUPPORTED_VERBS | UNSUPPORTED_VERBS
# words that can never be a paragraph name even when followed by a period
NOT_PROC_NAMES = VERBS | {
    "END-" + v for v in ("ACCEPT", "ADD", "CALL", "COMPUTE", "DELETE", "DISPLAY",
                         "DIVIDE", "EVALUATE", "IF", "MULTIPLY", "PERFORM", "READ",
                         "RETURN", "REWRITE", "SEARCH", "START", "STRING", "SUBTRACT",
                         "UNSTRING", "WRITE")} | {"ELSE", "WHEN", "THEN", "DECLARATIVES"}

FIGURATIVES = {
    "ZERO": "ZERO", "ZEROS": "ZERO", "ZEROES": "ZERO",
    "SPACE": "SPACE", "SPACES": "SPACE",
    "HIGH-VALUE": "HIGH-VALUE", "HIGH-VALUES": "HIGH-VALUE",
    "LOW-VALUE": "LOW-VALUE", "LOW-VALUES": "LOW-VALUE",
    "QUOTE": "QUOTE", "QUOTES": "QUOTE",
}
USAGES = {
    "DISPLAY": "DISPLAY",
    "COMP": "COMP", "COMPUTATIONAL": "COMP", "BINARY": "COMP",
    "COMP-4": "COMP", "COMPUTATIONAL-4": "COMP",
    "COMP-3": "COMP-3", "COMPUTATIONAL-3": "COMP-3", "PACKED-DECIMAL": "COMP-3",
}
UNSUPPORTED_USAGES = {
    "COMP-1", "COMP-2", "COMP-5", "COMP-6", "COMP-X", "COMP-N", "COMPUTATIONAL-1",
    "COMPUTATIONAL-2", "COMPUTATIONAL-5", "COMPUTATIONAL-X", "INDEX", "POINTER",
    "FLOAT-SHORT", "FLOAT-LONG", "BINARY-CHAR", "BINARY-SHORT", "BINARY-LONG",
    "BINARY-DOUBLE", "BINARY-C-LONG", "NATIONAL", "PROCEDURE-POINTER",
    "PROGRAM-POINTER", "FLOAT-DECIMAL-16", "FLOAT-DECIMAL-34",
}
FUNCTIONS = {
    "LENGTH", "BYTE-LENGTH", "UPPER-CASE", "LOWER-CASE", "MOD", "REM", "INTEGER",
    "INTEGER-PART", "MAX", "MIN", "NUMVAL", "ABS", "REVERSE", "TRIM",
}
CLASS_WORDS = {"NUMERIC", "ALPHABETIC", "ALPHABETIC-LOWER", "ALPHABETIC-UPPER"}
SIGN_WORDS = {"POSITIVE": "POSITIVE", "NEGATIVE": "NEGATIVE", "ZERO": "ZERO",
              "ZEROS": "ZERO", "ZEROES": "ZERO"}
REL_OPS = {"=", "<", ">", "<=", ">=", "<>"}
REL_WORDS = {"EQUAL", "EQUALS", "GREATER", "LESS"}
NEGATE = {"=": "<>", "<>": "=", "<": ">=", ">=": "<", ">": "<=", "<=": ">"}


class Parser:
    def __init__(self, text: str, name: str = ""):
        self.toks: list[Token] = tokenize(text)
        for t in self.toks:
            if t.kind == WORD and t.value in ("COPY", "REPLACE"):
                raise UnsupportedFeature(t.value, t.line)
        self.pos = 0
        self.prog = ir.Program(source_name=name)
        self.by_name: dict[str, list[int]] = {}
        self.cond_by_name: dict[str, list[tuple[int, int]]] = {}
        self.index_names: dict[str, int] = {}
        self.files: dict[str, ir.FileDef] = {}
        self.pending_status: list[tuple[ir.FileDef, list[str], int]] = []
        self.pending_assign: list[tuple[ir.FileDef, str, int]] = []
        self.pending_keys: list[tuple[ir.DataItem, list[tuple[str, bool]], int]] = []
        self.proc_sections: set[str] = set()
        self.proc_paras: dict[str, list[Optional[str]]] = {}
        self.cur_section: Optional[str] = None
        self._subj = None
        self._op: Optional[str] = None
        self._lenient = 0

    # ---------------------------------------------------------------- tokens
    @property
    def tok(self) -> Token:
        return self.toks[self.pos]

    def peek(self, k: int = 1) -> Token:
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def advance(self) -> Token:
        t = self.toks[self.pos]
        if t.kind != EOF:
            self.pos += 1
        return t

    def at(self, *words: str) -> bool:
        t = self.tok
        return t.kind == WORD and t.value in words

    def at_op(self, *ops: str) -> bool:
        t = self.tok
        return t.kind == OP and t.value in ops

    def accept(self, *words: str) -> bool:
        if self.at(*words):
            self.pos += 1
            return True
        return False

    def accept_op(self, op: str) -> bool:
        if self.at_op(op):
            self.pos += 1
            return True
        return False

    def expect(self, *words: str) -> Token:
        if not self.at(*words):
            self.fail(f"expected {' or '.join(words)}, found {self.show()}")
        return self.advance()

    def expect_op(self, op: str) -> None:
        if not self.accept_op(op):
            self.fail(f"expected {op!r}, found {self.show()}")

    def expect_dot(self) -> None:
        if self.tok.kind != DOT:
            self.fail(f"expected '.', found {self.show()}")
        self.pos += 1

    def show(self) -> str:
        t = self.tok
        return "end of file" if t.kind == EOF else repr(t.value)

    def fail(self, msg: str, line: Optional[int] = None):
        raise ParseError(msg, self.tok.line if line is None else line)

    def unsupported(self, feature: str, line: Optional[int] = None):
        raise UnsupportedFeature(feature, self.tok.line if line is None else line)

    def word(self) -> str:
        if self.tok.kind != WORD:
            self.fail(f"expected a name, found {self.show()}")
        return self.advance().value

    def skip_to_dot(self) -> None:
        while self.tok.kind not in (DOT, EOF):
            self.pos += 1
        self.expect_dot()

    # --------------------------------------------------------------- program
    def parse_program(self) -> ir.Program:
        if not self.at("IDENTIFICATION", "ID"):
            self.fail("expected IDENTIFICATION DIVISION")
        self.advance()
        self.expect("DIVISION")
        self.expect_dot()
        while not self.at("ENVIRONMENT", "DATA", "PROCEDURE") and self.tok.kind != EOF:
            if self.accept("PROGRAM-ID"):
                if self.tok.kind == DOT:
                    self.advance()
                if self.tok.kind not in (WORD, STR):
                    self.fail("expected program name")
                self.prog.program_id = self.advance().value.upper()
                if self.at("IS", "COMMON", "INITIAL", "RECURSIVE"):
                    self.unsupported("PROGRAM-ID attributes")
                self.expect_dot()
            else:
                # AUTHOR. etc.: comment paragraphs, skip to the period
                self.skip_to_dot()
        if not self.prog.program_id:
            self.fail("missing PROGRAM-ID")
        if self.accept("ENVIRONMENT"):
            self.expect("DIVISION")
            self.expect_dot()
            self.parse_environment()
        if self.accept("DATA"):
            self.expect("DIVISION")
            self.expect_dot()
            self.parse_data_division()
        self.finish_data()
        if self.tok.kind == EOF:
            return self.prog
        self.expect("PROCEDURE")
        self.expect("DIVISION")
        if self.at("USING", "RETURNING", "CHAINING"):
            self.unsupported("PROCEDURE DIVISION " + self.tok.value)
        self.expect_dot()
        self.parse_procedure()
        return self.prog

    # ----------------------------------------------------------- environment
    def parse_environment(self) -> None:
        while not self.at("DATA", "PROCEDURE") and self.tok.kind != EOF:
            if self.accept("CONFIGURATION"):
                self.expect("SECTION")
                self.expect_dot()
            elif self.at("SOURCE-COMPUTER", "OBJECT-COMPUTER"):
                self.advance()
                self.expect_dot()
                if not self.at_env_header():
                    self.skip_to_dot()
            elif self.at("SPECIAL-NAMES", "REPOSITORY"):
                line = self.tok.line
                name = self.advance().value
                self.expect_dot()
                if not self.at_env_header():
                    self.unsupported(name + " paragraph entries", line)
            elif self.accept("INPUT-OUTPUT"):
                self.expect("SECTION")
                self.expect_dot()
            elif self.accept("FILE-CONTROL"):
                self.expect_dot()
                while self.at("SELECT"):
                    self.parse_select()
            elif self.at("I-O-CONTROL"):
                self.unsupported("I-O-CONTROL")
            else:
                self.fail(f"unexpected {self.show()} in ENVIRONMENT DIVISION")

    def at_env_header(self) -> bool:
        return self.at("DATA", "PROCEDURE", "CONFIGURATION", "SOURCE-COMPUTER",
                       "OBJECT-COMPUTER", "SPECIAL-NAMES", "REPOSITORY",
                       "INPUT-OUTPUT", "FILE-CONTROL", "I-O-CONTROL") \
            or self.tok.kind == EOF

    def parse_select(self) -> None:
        line = self.advance().line
        fd = ir.FileDef(name="", line=line)
        if self.accept("OPTIONAL"):
            fd.optional = True
        fd.name = self.word()
        if fd.name in self.files:
            self.fail(f"duplicate SELECT {fd.name}", line)
        seen_assign = False
        while self.tok.kind != DOT:
            if self.tok.kind == EOF:
                self.fail("unterminated SELECT")
            if self.accept("ASSIGN"):
                self.accept("TO")
                for w in ("DISK", "DISC", "EXTERNAL", "DYNAMIC"):
                    if self.at(w) and self.peek().kind in (STR, WORD) and \
                            self.peek().value not in ("ORGANIZATION", "FILE", "ACCESS",
                                                      "STATUS", "SEQUENTIAL", "LINE"):
                        self.advance()
                if self.tok.kind == STR:
                    fd.assign = self.advance().value
                elif self.tok.kind == WORD:
                    w = self.advance()
                    if w.value in ("KEYBOARD", "PRINTER", "DISPLAY", "PRINTER-1"):
                        self.unsupported(f"ASSIGN TO {w.value}", w.line)
                    self.pending_assign.append((fd, w.value, w.line))
                else:
                    self.fail("expected file name after ASSIGN")
                seen_assign = True
            elif self.accept("ORGANIZATION"):
                self.accept("IS")
                self.parse_organization(fd)
            elif self.at("LINE", "SEQUENTIAL", "INDEXED", "RELATIVE"):
                self.parse_organization(fd)
            elif self.accept("ACCESS"):
                self.accept("MODE")
                self.accept("IS")
                if not self.accept("SEQUENTIAL"):
                    self.unsupported(f"ACCESS MODE {self.tok.value}")
            elif self.at("FILE", "STATUS"):
                self.accept("FILE")
                self.expect("STATUS")
                self.accept("IS")
                names = [self.word()]
                while self.accept("OF", "IN"):
                    names.append(self.word())
                self.pending_status.append((fd, names, line))
            else:
                self.unsupported(f"SELECT clause {self.tok.value}")
        self.expect_dot()
        if not seen_assign:
            self.fail(f"SELECT {fd.name} has no ASSIGN", line)
        self.files[fd.name] = fd
        self.prog.files.append(fd)

    def parse_organization(self, fd: ir.FileDef) -> None:
        if self.accept("LINE"):
            self.expect("SEQUENTIAL")
            fd.organization = "LINE SEQUENTIAL"
        elif self.accept("RECORD"):
            self.expect("SEQUENTIAL")
            fd.organization = "SEQUENTIAL"
        elif self.accept("SEQUENTIAL"):
            fd.organization = "SEQUENTIAL"
        else:
            self.unsupported(f"ORGANIZATION {self.tok.value}")

    # ------------------------------------------------------------------ data
    def parse_data_division(self) -> None:
        while not self.at("PROCEDURE") and self.tok.kind != EOF:
            if self.accept("FILE"):
                self.expect("SECTION")
                self.expect_dot()
                while self.at("FD"):
                    self.parse_fd()
                if self.at("SD"):
                    self.unsupported("SD (sort file)")
            elif self.accept("WORKING-STORAGE"):
                self.expect("SECTION")
                self.expect_dot()
                self.parse_entries("WORKING-STORAGE", None)
            elif self.at("LOCAL-STORAGE", "LINKAGE", "SCREEN", "REPORT",
                         "COMMUNICATION"):
                self.unsupported(self.tok.value + " SECTION")
            else:
                self.fail(f"unexpected {self.show()} in DATA DIVISION")

    def parse_fd(self) -> None:
        line = self.advance().line
        name = self.word()
        if name not in self.files:
            self.fail(f"FD {name} has no SELECT", line)
        fd = self.files[name]
        while self.tok.kind != DOT:
            if self.tok.kind == EOF:
                self.fail("unterminated FD")
            if self.at("LINAGE", "CODE-SET", "REPORT", "REPORTS", "EXTERNAL", "GLOBAL"):
                self.unsupported("FD clause " + self.tok.value)
            if self.at("RECORD") and self.peek().value in ("IS", "VARYING") and \
                    (self.peek().value == "VARYING" or self.peek(2).value == "VARYING"):
                self.unsupported("RECORD IS VARYING")
            self.advance()  # LABEL RECORDS, BLOCK CONTAINS, RECORD CONTAINS, DATA RECORD: no effect
        self.expect_dot()
        roots = self.parse_entries("FILE", fd)
        if not roots:
            self.fail(f"FD {name} has no record description", line)
        fd.records = roots

    def parse_entries(self, section: str, fd: Optional[ir.FileDef]) -> list[int]:
        roots: list[int] = []
        stack: list[ir.DataItem] = []
        last: Optional[ir.DataItem] = None
        while self.tok.kind == NUM:
            t = self.advance()
            level = int(t.value)
            line = t.line
            if level == 66:
                self.unsupported("level 66 RENAMES", line)
            if level == 78:
                self.unsupported("level 78 constant", line)
            if level == 88:
                if last is None:
                    self.fail("88 level without a preceding item", line)
                self.parse_88(last, line)
                continue
            if not (1 <= level <= 49 or level == 77):
                self.fail(f"invalid level number {level}", line)
            item = ir.DataItem(id=len(self.prog.items), level=level, name="FILLER",
                               is_filler=True, section=section, line=line)
            if self.tok.kind == WORD and self.tok.value == "FILLER":
                self.advance()
            elif self.tok.kind == WORD and not self.is_clause_start():
                item.name = self.advance().value
                item.is_filler = False
            clauses = self.parse_clauses(item)
            # tree position
            if level in (1, 77):
                stack = []
            else:
                while stack and stack[-1].level >= level:
                    stack.pop()
                if not stack:
                    self.fail(f"level {level} item {item.name} outside a record", line)
            self.prog.items.append(item)
            if not item.is_filler:
                self.by_name.setdefault(item.name, []).append(item.id)
            if stack:
                parent = stack[-1]
                if parent.pic is not None:
                    self.fail(f"elementary item {parent.name} has subordinate items",
                              line)
                item.parent = parent.id
                parent.children.append(item.id)
                item.record = parent.record
            else:
                item.record = item.id
                roots.append(item.id)
                if fd is not None:
                    item.file = fd.name
            item._clauses = clauses  # type: ignore[attr-defined]
            stack.append(item)
            last = item
        return roots

    def is_clause_start(self) -> bool:
        return self.at("PIC", "PICTURE", "USAGE", "VALUE", "VALUES", "OCCURS",
                       "REDEFINES", "SIGN", "JUSTIFIED", "JUST", "BLANK", "SYNC",
                       "SYNCHRONIZED", "EXTERNAL", "GLOBAL", "LEADING", "TRAILING") \
            or (self.tok.kind == WORD and (self.tok.value in USAGES
                                           or self.tok.value in UNSUPPORTED_USAGES))

    def parse_clauses(self, item: ir.DataItem) -> dict:
        c: dict = {}
        while self.tok.kind != DOT:
            t = self.tok
            if t.kind == EOF:
                self.fail("unterminated data description")
            if self.accept("REDEFINES"):
                c["redefines"] = (self.word(), t.line)
            elif self.accept("PIC", "PICTURE"):
                if self.tok.kind != PIC:
                    self.fail("expected PICTURE string")
                item.pic = self.advance().value
            elif self.at("USAGE") or (t.kind == WORD and (
                    t.value in USAGES or t.value in UNSUPPORTED_USAGES)):
                if self.accept("USAGE"):
                    self.accept("IS")
                u = self.word()
                if u in UNSUPPORTED_USAGES:
                    self.unsupported(f"USAGE {u}", t.line)
                if u not in USAGES:
                    self.fail(f"unknown USAGE {u}", t.line)
                c["usage"] = USAGES[u]
            elif self.at("SIGN", "LEADING", "TRAILING"):
                if self.accept("SIGN"):
                    self.accept("IS")
                lead = self.expect("LEADING", "TRAILING").value == "LEADING"
                sep = self.accept("SEPARATE")
                if sep:
                    self.accept("CHARACTER")
                c["sign"] = (lead, sep)
            elif self.accept("OCCURS"):
                if self.tok.kind != NUM:
                    self.fail("expected OCCURS count")
                item.occurs = int(self.advance().value)
                if self.at("TO") or self.at("DEPENDING"):
                    self.unsupported("OCCURS ... DEPENDING ON", t.line)
                if item.occurs < 1:
                    self.fail("OCCURS count must be positive", t.line)
                self.accept("TIMES")
                keys: list[tuple[str, bool]] = []
                while True:
                    if self.at("ASCENDING", "DESCENDING"):
                        asc = self.advance().value == "ASCENDING"
                        self.accept("KEY")
                        self.accept("IS")
                        while self.tok.kind == WORD and not self.is_clause_start() \
                                and not self.at("INDEXED", "ASCENDING", "DESCENDING"):
                            keys.append((self.advance().value, asc))
                    elif self.accept("INDEXED"):
                        self.accept("BY")
                        while self.tok.kind == WORD and not self.is_clause_start() \
                                and not self.at("INDEXED", "ASCENDING", "DESCENDING"):
                            item.indexes.append(self.advance().value)
                    elif self.at("DEPENDING"):
                        self.unsupported("OCCURS ... DEPENDING ON", t.line)
                    else:
                        break
                if keys:
                    self.pending_keys.append((item, keys, t.line))
            elif self.accept("VALUE", "VALUES"):
                self.accept("IS", "ARE")
                item.value = self.parse_literal()
            elif self.accept("JUSTIFIED", "JUST"):
                self.accept("RIGHT")
                item.justified_right = True
            elif self.accept("BLANK"):
                self.accept("WHEN")
                self.expect("ZERO", "ZEROS", "ZEROES")
                item.blank_when_zero = True
            elif self.at("SYNC", "SYNCHRONIZED", "EXTERNAL", "GLOBAL", "BASED", "ANY",
                         "RENAMES", "CONSTANT", "TYPEDEF", "SAME"):
                self.unsupported(f"data clause {t.value}", t.line)
            else:
                self.fail(f"unexpected {self.show()} in data description of {item.name}")
        self.expect_dot()
        return c

    def parse_88(self, parent: ir.DataItem, line: int) -> None:
        name = self.word()
        self.expect("VALUE", "VALUES")
        self.accept("IS", "ARE")
        cn = ir.ConditionName(name=name, line=line)
        while self.tok.kind != DOT:
            if self.at("WHEN", "FALSE"):
                self.unsupported("88 level WHEN SET TO FALSE", line)
            low = self.parse_literal()
            high = None
            if self.accept("THRU", "THROUGH"):
                high = self.parse_literal()
            cn.values.append(ir.ValueRange(low=low, high=high))
        if not cn.values:
            self.fail("88 level without values", line)
        self.expect_dot()
        self.cond_by_name.setdefault(name, []).append((parent.id, len(parent.conditions)))
        parent.conditions.append(cn)

    def at_literal(self) -> bool:
        t = self.tok
        if t.kind in (NUM, STR):
            return True
        if t.kind == OP and t.value in "+-" and self.peek().kind == NUM:
            return True
        return t.kind == WORD and (t.value in FIGURATIVES or t.value == "ALL")

    def parse_literal(self) -> ir.Node:
        t = self.tok
        if t.kind == STR:
            self.advance()
            return ir.StrLit(t.value)
        if t.kind == OP and t.value in "+-" and self.peek().kind == NUM:
            self.advance()
            return self.num_lit(self.advance().value, t.value)
        if t.kind == NUM:
            self.advance()
            return self.num_lit(t.value, "")
        if t.kind == WORD and t.value in FIGURATIVES:
            self.advance()
            return ir.Figurative(FIGURATIVES[t.value])
        if t.kind == WORD and t.value == "ALL":
            self.advance()
            u = self.tok
            if u.kind == STR:
                self.advance()
                if not u.value:
                    self.fail("ALL with an empty literal")
                return ir.Figurative("ALL", u.value)
            if u.kind == WORD and u.value in FIGURATIVES:
                self.advance()
                return ir.Figurative(FIGURATIVES[u.value])
            self.fail("expected literal after ALL")
        if t.kind == WORD and t.value in ("NULL", "NULLS"):
            self.unsupported("NULL")
        self.fail(f"expected a literal, found {self.show()}")

    @staticmethod
    def num_lit(text: str, sign: str) -> ir.NumLit:
        ip, _, fp = text.partition(".")
        return ir.NumLit(value=("-" if sign == "-" else "") + text,
                         digits=len(ip) + len(fp), scale=len(fp), signed=bool(sign))

    # ---- layout
    def finish_data(self) -> None:
        prog = self.prog
        # RETURN-CODE special register (GnuCOBOL: signed binary long)
        rc = ir.DataItem(id=len(prog.items), level=77, name="RETURN-CODE",
                         section="SPECIAL", pic="S9(9)", usage="COMP")
        rc._clauses = {"usage": "COMP"}  # type: ignore[attr-defined]
        rc.record = rc.id
        prog.items.append(rc)
        self.by_name.setdefault("RETURN-CODE", []).append(rc.id)
        prog.return_code = rc.id

        for it in prog.items:
            if it.parent is None:
                self.resolve_clauses(it, "DISPLAY", None)
        for it in prog.items:
            if it.parent is None:
                self.compute_length(it)
        for it in prog.items:
            if it.parent is None:
                if "redefines" in it._clauses:  # type: ignore[attr-defined]
                    it.offset = 0
                self.assign_offsets(it, [])
        # record buffers
        fd_first: dict[str, int] = {}
        for it in prog.items:
            if it.parent is not None:
                continue
            root = it.id
            if it.file is not None:
                root = fd_first.setdefault(it.file, it.id)
            elif it.redefines is not None:
                root = prog.items[it.redefines].record
            if root != it.id:
                self.set_record(it, root)
                r = prog.items[root]
                r.storage_length = max(r.storage_length, it.length * max(it.occurs, 1))
            else:
                it.storage_length = max(it.storage_length,
                                        it.length * max(it.occurs, 1))
                prog.records.append(it.id)
        for fd in prog.files:
            if not fd.records:
                self.fail(f"SELECT {fd.name} has no FD", fd.line)
            fd.record_length = max(prog.items[r].length for r in fd.records)
        for it in prog.items:
            if it.level in (1, 77) and it.occurs:
                self.fail("OCCURS on a level 01/77 item", it.line)
            del it._clauses  # type: ignore[attr-defined]
            for ix in it.indexes:
                if ix in self.index_names or ix in self.by_name:
                    self.fail(f"duplicate index name {ix}", it.line)
                self.index_names[ix] = it.id
        for it, keys, line in self.pending_keys:
            for name, asc in keys:
                kid = self.resolve_name(name, [], line)
                it.keys.append(ir.SortKey(item=kid, name=name, ascending=asc))
        for fd, names, line in self.pending_status:
            iid = self.resolve_name(names[0], names[1:], line)
            fd.status = ir.Ref(item=iid, name=names[0], line=line)
        for fd, name, line in self.pending_assign:
            if name in self.by_name:
                fd.assign_item = self.resolve_name(name, [], line)
                self.unsupported("ASSIGN TO a data item (dynamic file name)", line)
            fd.assign = name

    def set_record(self, it: ir.DataItem, root: int) -> None:
        it.record = root
        for c in it.children:
            self.set_record(self.prog.items[c], root)

    def resolve_clauses(self, it: ir.DataItem, usage: str, sign) -> None:
        c = it._clauses  # type: ignore[attr-defined]
        usage = c.get("usage", usage)
        sign = c.get("sign", sign)
        if "redefines" in c:
            name, line = c["redefines"]
            sibs = [self.prog.items[i] for i in
                    (self.prog.items[it.parent].children if it.parent is not None
                     else [x.id for x in self.prog.items
                           if x.parent is None and x.section == it.section])]
            cands = [s for s in sibs if s.name == name and s.id < it.id
                     and s.level == it.level]
            if not cands:
                self.fail(f"REDEFINES target {name} not found at the same level", line)
            tgt = cands[-1]
            if tgt.redefines is not None:
                tgt = self.prog.items[tgt.redefines]
            it.redefines = tgt.id
        if it.children:
            if it.pic is not None:
                self.fail(f"group item {it.name} has a PICTURE", it.line)
            it.category = "group"
            it.usage = "DISPLAY"
            if it.justified_right or it.blank_when_zero:
                self.fail(f"invalid clause on group item {it.name}", it.line)
            for ch in it.children:
                self.resolve_clauses(self.prog.items[ch], usage, sign)
            return
        if it.pic is None:
            self.fail(f"elementary item {it.name} has no PICTURE", it.line)
        info = picture.analyze(it.pic, it.line)
        it.category = info["category"]
        it.pic_expanded = info["expanded"]
        it.digits, it.scale, it.signed = info["digits"], info["scale"], info["signed"]
        if it.category == "numeric":
            it.usage = usage
            if sign and it.signed and usage == "DISPLAY":
                it.sign_leading, it.sign_separate = sign
        else:
            it.usage = "DISPLAY"
            if usage != "DISPLAY":
                self.fail(f"USAGE {usage} on non-numeric item {it.name}", it.line)
        it.length = picture.storage_size(info, it.usage, it.sign_separate)

    def compute_length(self, it: ir.DataItem) -> int:
        if it.children:
            total = 0
            for ch in it.children:
                child = self.prog.items[ch]
                n = self.compute_length(child) * max(child.occurs, 1)
                if child.redefines is None:
                    total += n
            it.length = total
        return it.length

    def assign_offsets(self, it: ir.DataItem, dims: list) -> None:
        if it.occurs:
            dims = dims + [ir.Dim(count=it.occurs, stride=it.length, item=it.id)]
        if len(dims) > 2:
            self.unsupported("tables with more than 2 dimensions", it.line)
        it.dims = [ir.Dim(d.count, d.stride, d.item) for d in dims]
        off = it.offset
        for ch in it.children:
            child = self.prog.items[ch]
            if child.redefines is not None:
                child.offset = self.prog.items[child.redefines].offset
            else:
                child.offset = off
                off += child.length * max(child.occurs, 1)
            self.assign_offsets(child, dims)

    # ------------------------------------------------------------ name lookup
    def ancestors(self, it: ir.DataItem) -> list[str]:
        out = []
        p = it.parent
        last = it
        while p is not None:
            last = self.prog.items[p]
            out.append(last.name)
            p = last.parent
        if last.file:
            out.append(last.file)
        return out

    @staticmethod
    def _qual_match(chain: list[str], quals: list[str]) -> bool:
        i = 0
        for q in quals:
            while i < len(chain) and chain[i] != q:
                i += 1
            if i == len(chain):
                return False
            i += 1
        return True

    def resolve_name(self, name: str, quals: list[str], line: int) -> int:
        cands = [i for i in self.by_name.get(name, [])
                 if self._qual_match(self.ancestors(self.prog.items[i]), quals)]
        full = " OF ".join([name] + quals)
        if not cands:
            self.fail(f"undefined data name {full}", line)
        if len(cands) > 1:
            self.fail(f"ambiguous data name {full}", line)
        return cands[0]

    def resolve_cond(self, name: str, quals: list[str], line: int) -> tuple[int, int]:
        cands = []
        for pid, idx in self.cond_by_name.get(name, []):
            p = self.prog.items[pid]
            if self._qual_match([p.name] + self.ancestors(p), quals):
                cands.append((pid, idx))
        full = " OF ".join([name] + quals)
        if not cands:
            self.fail(f"undefined condition name {full}", line)
        if len(cands) > 1:
            self.fail(f"ambiguous condition name {full}", line)
        return cands[0]

    def is_data_name(self, t: Optional[Token] = None) -> bool:
        t = t or self.tok
        return t.kind == WORD and t.value in self.by_name and t.value not in VERBS

    def is_cond_name(self, t: Optional[Token] = None) -> bool:
        t = t or self.tok
        return t.kind == WORD and t.value in self.cond_by_name \
            and t.value not in self.by_name

    def is_index_name(self, t: Optional[Token] = None) -> bool:
        t = t or self.tok
        return t.kind == WORD and t.value in self.index_names

    def parse_quals(self) -> list[str]:
        quals = []
        while self.at("OF", "IN"):
            self.advance()
            quals.append(self.word())
        return quals

    def _is_refmod(self) -> bool:
        """At '(': is there a ':' at depth 1 before the matching ')'?"""
        depth = 0
        i = self.pos
        while i < len(self.toks):
            t = self.toks[i]
            if t.kind == OP and t.value == "(":
                depth += 1
            elif t.kind == OP and t.value == ")":
                depth -= 1
                if depth == 0:
                    return False
            elif t.kind == OP and t.value == ":" and depth == 1:
                return True
            elif t.kind in (DOT, EOF):
                return False
            i += 1
        return False

    def parse_subscripts(self, ndims: int, name: str, line: int) -> list:
        subs: list = []
        if ndims and self.at_op("(") and not self._is_refmod():
            self.advance()
            while not self.at_op(")"):
                if self.at("ALL"):
                    self.unsupported("subscript ALL")
                subs.append(self.parse_expr())
            self.advance()
        if len(subs) != ndims and not (self._lenient and not subs):
            self.fail(f"{name} needs {ndims} subscript(s), found {len(subs)}", line)
        return subs

    def parse_ref(self, subs_optional: bool = False) -> ir.Ref:
        t = self.tok
        if not self.is_data_name():
            self.fail(f"expected a data name, found {self.show()}")
        self.advance()
        quals = self.parse_quals()
        iid = self.resolve_name(t.value, quals, t.line)
        it = self.prog.items[iid]
        if subs_optional:
            self._lenient += 1
        try:
            subs = self.parse_subscripts(len(it.dims), it.name, t.line)
        finally:
            if subs_optional:
                self._lenient -= 1
        ref = ir.Ref(item=iid, name=it.name, subscripts=subs, line=t.line)
        if self.at_op("(") and self._is_refmod():
            self.advance()
            ref.refmod_start = self.parse_expr()
            self.expect_op(":")
            if not self.at_op(")"):
                ref.refmod_length = self.parse_expr()
            self.expect_op(")")
        return ref

    def parse_cond_ref(self) -> ir.CondNameRef:
        t = self.advance()
        quals = self.parse_quals()
        pid, idx = self.resolve_cond(t.value, quals, t.line)
        p = self.prog.items[pid]
        subs = self.parse_subscripts(len(p.dims), t.value, t.line)
        return ir.CondNameRef(item=pid, index=idx, name=t.value, subscripts=subs,
                              line=t.line)

    # ------------------------------------------------------------ expressions
    def at_operand(self) -> bool:
        t = self.tok
        if t.kind in (NUM, STR):
            return True
        if t.kind == OP and t.value in "+-" and self.peek().kind == NUM:
            return True
        if t.kind != WORD:
            return False
        if t.value in FIGURATIVES or t.value in ("ALL", "FUNCTION"):
            return True
        if t.value == "LENGTH" and self.peek().value == "OF":
            return True
        return self.is_data_name() or self.is_index_name()

    def parse_operand(self) -> ir.Node:
        """Identifier, literal, figurative constant or FUNCTION call (no arithmetic)."""
        t = self.tok
        if self.at_literal():
            return self.parse_literal()
        if t.kind == WORD:
            if t.value == "FUNCTION":
                return self.parse_function()
            if t.value == "LENGTH" and self.peek().value == "OF":
                self.advance()
                self.advance()
                return ir.FuncCall("LENGTH", [self.parse_ref(subs_optional=True)],
                                   t.line)
            if self.is_index_name():
                self.advance()
                return ir.IndexRef(t.value, self.index_names[t.value])
            if self.is_data_name():
                return self.parse_ref()
            if t.value in ("ADDRESS", "NULL", "NULLS"):
                self.unsupported("pointers / " + t.value)
            if t.value in ("TALLY", "WHEN-COMPILED", "DEBUG-ITEM", "SORT-RETURN",
                           "NUMBER-OF-CALL-PARAMETERS"):
                self.unsupported("special register " + t.value)
        self.fail(f"expected an identifier or literal, found {self.show()}")

    def parse_function(self) -> ir.FuncCall:
        line = self.advance().line
        name = self.word()
        if name not in FUNCTIONS:
            self.unsupported(f"FUNCTION {name}", line)
        args: list = []
        if self.accept_op("("):
            if name in ("LENGTH", "BYTE-LENGTH"):
                self._lenient += 1
            try:
                while not self.at_op(")"):
                    if name == "TRIM" and self.at("LEADING", "TRAILING"):
                        args.append(ir.StrLit(self.advance().value))
                    else:
                        args.append(self.parse_expr())
            finally:
                if name in ("LENGTH", "BYTE-LENGTH"):
                    self._lenient -= 1
            self.advance()
        if name == "BYTE-LENGTH":
            name = "LENGTH"
        # cobc reads `F(A, -1)` as two arguments, but the separator comma is gone after lexing and
        # `A -1` would be folded into one subtraction here.  Refuse rather than mistranslate.
        if any(isinstance(a, ir.BinOp) and a.op in "+-" for a in args):
            self.unsupported(f"FUNCTION {name} with a signed or additive argument (ambiguous)", line)
        nargs = len([a for a in args])
        ok = {"MOD": (2, 2), "REM": (2, 2), "MAX": (1, 99), "MIN": (1, 99),
              "TRIM": (1, 2)}.get(name, (1, 1))
        if not ok[0] <= nargs <= ok[1]:
            self.fail(f"wrong number of arguments for FUNCTION {name}", line)
        return ir.FuncCall(name, args, line)

    def parse_expr(self) -> ir.Node:
        left = self.parse_term()
        while self.at_op("+", "-"):
            op = self.advance().value
            left = ir.BinOp(op, left, self.parse_term())
        return left

    def parse_term(self) -> ir.Node:
        left = self.parse_power()
        while self.at_op("*", "/"):
            op = self.advance().value
            left = ir.BinOp(op, left, self.parse_power())
        return left

    def parse_power(self) -> ir.Node:
        base = self.parse_unary()
        if self.accept_op("**"):
            return ir.BinOp("**", base, self.parse_power())
        return base

    def parse_unary(self) -> ir.Node:
        if self.at_op("+", "-"):
            sign = self.advance().value
            if self.tok.kind == NUM:
                return self.num_lit(self.advance().value, sign)
            operand = self.parse_unary()
            return operand if sign == "+" else ir.UnaryOp("-", operand)
        if self.accept_op("("):
            e = self.parse_expr()
            self.expect_op(")")
            return e
        return self.parse_operand()

    # ------------------------------------------------------------- conditions
    def parse_condition(self) -> ir.Node:
        saved = (self._subj, self._op)
        self._subj, self._op = None, None
        try:
            return self.parse_or()
        finally:
            self._subj, self._op = saved

    def parse_or(self) -> ir.Node:
        terms = [self.parse_and()]
        while self.accept("OR"):
            terms.append(self.parse_and())
        return terms[0] if len(terms) == 1 else ir.Or(terms)

    def parse_and(self) -> ir.Node:
        terms = [self.parse_not()]
        while self.accept("AND"):
            terms.append(self.parse_not())
        return terms[0] if len(terms) == 1 else ir.And(terms)

    def at_relop(self, t: Optional[Token] = None) -> bool:
        t = t or self.tok
        return (t.kind == OP and t.value in REL_OPS) or \
            (t.kind == WORD and t.value in REL_WORDS)

    def parse_not(self) -> ir.Node:
        if self.at("NOT"):
            if self._subj is not None and self.at_relop(self.peek()):
                return self.parse_simple_cond()
            self.advance()
            return ir.Not(self.parse_not())
        return self.parse_simple_cond()

    def parse_relop(self) -> str:
        neg = self.accept("NOT")
        t = self.advance()
        if t.kind == OP and t.value in REL_OPS:
            op = t.value
        elif t.value in ("EQUAL", "EQUALS"):
            self.accept("TO")
            op = "="
        elif t.value in ("GREATER", "LESS"):
            self.accept("THAN")
            op = ">" if t.value == "GREATER" else "<"
            if self.at("OR") and self.peek().value == "EQUAL":
                self.advance()
                self.advance()
                self.accept("TO")
                op += "="
        else:
            self.fail(f"expected a relational operator, found {t.value!r}", t.line)
        return NEGATE[op] if neg else op

    def parse_simple_cond(self) -> ir.Node:
        # abbreviated: [NOT] relop object
        if self._subj is not None and (
                self.at_relop() or (self.at("NOT") and self.at_relop(self.peek()))
                or (self.at("IS") and (self.at_relop(self.peek())
                                       or self.peek().value == "NOT"))):
            self.accept("IS")
            op = self.parse_relop()
            self._op = op
            return ir.Relation(op, self._subj, self.parse_expr())
        if self.is_cond_name():
            return self.parse_cond_ref()
        save = self.pos
        e = None
        try:
            e = self.parse_expr()
        except ParseError:
            self.pos = save
        if e is not None:
            had_is = self.accept("IS")
            t = self.tok
            neg_ahead = self.at("NOT")
            nxt = self.peek() if neg_ahead else t
            if nxt.kind == WORD and nxt.value in CLASS_WORDS:
                neg = self.accept("NOT")
                return ir.ClassCond(e, self.advance().value, neg)
            if nxt.kind == WORD and nxt.value in SIGN_WORDS:
                neg = self.accept("NOT")
                return ir.SignCond(e, SIGN_WORDS[self.advance().value], neg)
            if self.at_relop(nxt):
                op = self.parse_relop()
                self._subj, self._op = e, op
                return ir.Relation(op, e, self.parse_expr())
            if had_is:
                self.fail(f"unexpected {self.show()} after IS")
            if self._subj is not None and self._op is not None:
                return ir.Relation(self._op, self._subj, e)
            self.pos = save
        if self.at_op("("):
            self.advance()
            c = self.parse_or()
            self.expect_op(")")
            return c
        self.fail(f"invalid condition near {self.show()}")

    # -------------------------------------------------------------- procedure
    def prescan_procedure(self) -> None:
        i = self.pos
        start = True
        section: Optional[str] = None
        while i < len(self.toks):
            t = self.toks[i]
            if t.kind == EOF:
                break
            if start and t.kind in (WORD, NUM) and t.value not in NOT_PROC_NAMES:
                n1 = self.toks[i + 1]
                if n1.kind == DOT:
                    if t.kind == NUM:
                        raise UnsupportedFeature("all-numeric paragraph name", t.line)
                    self.proc_paras.setdefault(t.value, []).append(section)
                elif n1.kind == WORD and n1.value == "SECTION":
                    section = t.value
                    self.proc_sections.add(t.value)
            start = t.kind == DOT
            i += 1

    def parse_procedure(self) -> None:
        if self.at("DECLARATIVES"):
            self.unsupported("DECLARATIVES")
        self.prescan_procedure()
        sec = ir.Section(name=None, line=self.tok.line)
        para = ir.Paragraph(name=None, line=self.tok.line)
        sec.paragraphs.append(para)
        self.prog.sections.append(sec)
        while self.tok.kind != EOF:
            t = self.tok
            if t.kind == WORD and t.value not in NOT_PROC_NAMES \
                    and self.peek().kind == DOT:
                self.advance()
                self.advance()
                para = ir.Paragraph(name=t.value, line=t.line)
                sec.paragraphs.append(para)
                continue
            if t.kind == WORD and self.peek().kind == WORD and \
                    self.peek().value == "SECTION" and t.value not in NOT_PROC_NAMES:
                self.advance()
                self.advance()
                if self.tok.kind == NUM:
                    self.advance()  # segment number
                self.expect_dot()
                self.cur_section = t.value
                sec = ir.Section(name=t.value, line=t.line)
                para = ir.Paragraph(name=None, line=t.line)
                sec.paragraphs.append(para)
                self.prog.sections.append(sec)
                continue
            if t.kind == WORD and t.value == "END" and self.peek().value == "PROGRAM":
                self.skip_to_dot()
                if self.tok.kind != EOF:
                    self.unsupported("multiple programs in one source file")
                break
            line = t.line
            stmts = self.parse_statements()
            if self.tok.kind != DOT:
                if self.tok.kind == WORD and self.tok.value in UNSUPPORTED_VERBS:
                    self.unsupported(self.tok.value + " statement")
                self.fail(f"unexpected {self.show()}")
            self.advance()
            para.sentences.append(ir.Sentence(statements=stmts, line=line))
        # drop empty unnamed paragraphs / the empty leading unnamed section
        for s in self.prog.sections:
            s.paragraphs = [p for p in s.paragraphs if p.name is not None or p.sentences]
        self.prog.sections = [s for s in self.prog.sections
                              if s.name is not None or s.paragraphs]

    def parse_statements(self) -> list:
        stmts = []
        while self.tok.kind == WORD and self.tok.value in SUPPORTED_VERBS:
            stmts.append(self.parse_statement())
        if self.tok.kind == WORD and self.tok.value in UNSUPPORTED_VERBS:
            self.unsupported(self.tok.value + " statement")
        return stmts

    def parse_statement(self) -> ir.Node:
        t = self.advance()
        fn = getattr(self, "st_" + t.value.lower().replace("-", "_"))
        return fn(t.line)

    def proc_ref(self) -> ir.ProcRef:
        t = self.tok
        if t.kind != WORD:
            self.fail(f"expected a procedure name, found {self.show()}")
        self.advance()
        name = t.value
        if self.at("OF", "IN"):
            self.advance()
            sname = self.word()
            if sname not in self.proc_paras.get(name, []):
                self.fail(f"undefined procedure {name} OF {sname}", t.line)
            return ir.ProcRef(name=name, is_section=False, section=sname)
        if name in self.proc_paras:
            secs = self.proc_paras[name]
            if len(secs) == 1:
                return ir.ProcRef(name=name, section=secs[0])
            if secs.count(self.cur_section) == 1:
                return ir.ProcRef(name=name, section=self.cur_section)
            self.fail(f"ambiguous procedure name {name}", t.line)
        if name in self.proc_sections:
            return ir.ProcRef(name=name, is_section=True)
        self.fail(f"undefined procedure name {name}", t.line)

    def is_proc_name(self) -> bool:
        t = self.tok
        return t.kind == WORD and (t.value in self.proc_paras
                                   or t.value in self.proc_sections) \
            and not self.is_data_name()

    # ---- simple statements
    def st_continue(self, line):
        return ir.Continue(line=line)

    def st_next(self, line):
        self.expect("SENTENCE")
        return ir.NextSentence(line=line)

    def st_exit(self, line):
        if self.accept("PARAGRAPH"):
            return ir.Exit("PARAGRAPH", line)
        if self.accept("SECTION"):
            return ir.Exit("SECTION", line)
        if self.accept("PERFORM"):
            return ir.Exit("PERFORM CYCLE" if self.accept("CYCLE") else "PERFORM", line)
        if self.accept("PROGRAM"):
            return ir.Exit("PROGRAM", line)
        return ir.Exit("EXIT", line)

    def st_stop(self, line):
        if not self.accept("RUN"):
            self.unsupported("STOP literal", line)
        ret = None
        if self.accept("RETURNING", "GIVING"):
            ret = self.parse_operand()
        elif self.accept("WITH"):
            self.unsupported("STOP RUN WITH STATUS", line)
        return ir.StopRun(returning=ret, line=line)

    def st_goback(self, line):
        if self.at("RETURNING", "GIVING"):
            self.advance()
            return ir.StopRun(returning=self.parse_operand(), line=line)
        return ir.StopRun(line=line)

    def st_go(self, line):
        self.accept("TO")
        target = self.proc_ref()
        if self.is_proc_name() or self.at("DEPENDING"):
            self.unsupported("GO TO ... DEPENDING ON", line)
        return ir.GoTo(target=target, line=line)

    def st_move(self, line):
        if self.at("CORRESPONDING", "CORR"):
            self.unsupported("MOVE CORRESPONDING", line)
        src = self.parse_operand()
        self.expect("TO")
        targets = [self.parse_ref()]
        while self.is_data_name():
            targets.append(self.parse_ref())
        return ir.Move(source=src, targets=targets, line=line)

    def st_initialize(self, line):
        targets = [self.parse_ref()]
        while self.is_data_name():
            targets.append(self.parse_ref())
        if self.at("REPLACING", "WITH", "ALL", "THEN", "DEFAULT"):
            self.unsupported("INITIALIZE ... " + self.tok.value, line)
        return ir.Initialize(targets=targets, line=line)

    def st_set(self, line):
        if self.is_cond_name():
            conds = [self.parse_cond_ref()]
            while self.is_cond_name():
                conds.append(self.parse_cond_ref())
            self.expect("TO")
            if self.at("FALSE"):
                self.unsupported("SET condition-name TO FALSE", line)
            self.expect("TRUE")
            return ir.SetCondition(conditions=conds, line=line)
        if self.at("ADDRESS", "ENVIRONMENT"):
            self.unsupported("SET " + self.tok.value, line)
        targets = []
        while self.is_index_name() or self.is_data_name():
            targets.append(self.parse_operand())
        if not targets:
            self.fail(f"invalid SET target {self.show()}")
        if self.accept("TO"):
            if self.at("TRUE", "FALSE", "ON", "OFF", "NULL", "ADDRESS", "ENTRY"):
                self.unsupported("SET ... TO " + self.tok.value, line)
            return ir.SetIndex(targets=targets, op="TO", value=self.parse_operand(),
                               line=line)
        op = self.expect("UP", "DOWN").value
        self.expect("BY")
        return ir.SetIndex(targets=targets, op=op, value=self.parse_operand(), line=line)

    def st_display(self, line):
        items = []
        while self.at_operand():
            items.append(self.parse_operand())
        if not items:
            self.fail("DISPLAY without operands", line)
        st = ir.Display(items=items, line=line)
        while True:
            if self.accept("UPON"):
                w = self.word()
                if w in ("CONSOLE", "SYSOUT", "STDOUT", "SYSLIST", "SYSLST"):
                    st.upon = "STDOUT"
                elif w in ("SYSERR", "STDERR"):
                    st.upon = "STDERR"
                else:
                    self.unsupported(f"DISPLAY UPON {w}", line)
            elif self.at("WITH") and self.peek().value == "NO":
                self.advance()
            elif self.accept("NO"):
                self.expect("ADVANCING")
                st.no_advancing = True
            elif self.at("AT", "LINE", "COLUMN", "COL", "WITH", "ERASE"):
                self.unsupported("screen DISPLAY", line)
            else:
                break
        self.accept("END-DISPLAY")
        return st

    def st_accept(self, line):
        target = self.parse_ref()
        if self.accept("FROM"):
            w = self.word()
            if w not in ("CONSOLE", "SYSIN", "STDIN"):
                self.unsupported(f"ACCEPT ... FROM {w}", line)
        elif self.at("AT", "LINE", "COLUMN", "COL", "WITH"):
            self.unsupported("screen ACCEPT", line)
        self.accept("END-ACCEPT")
        return ir.Accept(target=target, line=line)

    # ---- arithmetic
    def parse_rounded(self) -> bool:
        if self.accept("ROUNDED"):
            if self.at("MODE"):
                self.unsupported("ROUNDED MODE")
            return True
        return False

    def parse_arith_list(self) -> list[tuple[ir.Node, bool]]:
        out = []
        while self.at_operand():
            op = self.parse_operand()
            out.append((op, self.parse_rounded()))
        if not out:
            self.fail(f"expected an operand, found {self.show()}")
        return out

    def to_targets(self, lst) -> list:
        out = []
        for op, rounded in lst:
            if not isinstance(op, ir.Ref):
                self.fail("arithmetic result must be a data item")
            out.append(ir.ArithTarget(ref=op, rounded=rounded))
        return out

    def single(self, lst, what: str) -> ir.Node:
        if len(lst) != 1 or lst[0][1]:
            self.fail(f"exactly one operand expected {what} with GIVING")
        return lst[0][0]

    def parse_size_error(self, st, end_word: str):
        for _ in range(2):
            if self.at("ON") and self.peek().value == "SIZE" or self.at("SIZE"):
                self.accept("ON")
                self.expect("SIZE")
                self.expect("ERROR")
                st.on_size_error = self.parse_statements()
            elif self.at("NOT") and (self.peek().value == "SIZE" or (
                    self.peek().value == "ON" and self.peek(2).value == "SIZE")):
                self.advance()
                self.accept("ON")
                self.expect("SIZE")
                self.expect("ERROR")
                st.not_on_size_error = self.parse_statements()
        self.accept(end_word)
        return st

    def operands_until(self, *stops: str) -> list:
        out = []
        while not self.at(*stops):
            if not self.at_operand():
                self.fail(f"expected {' or '.join(stops)}, found {self.show()}")
            out.append(self.parse_operand())
        if not out:
            self.fail(f"expected an operand, found {self.show()}")
        return out

    def st_add(self, line):
        if self.at("CORRESPONDING", "CORR"):
            self.unsupported("ADD CORRESPONDING", line)
        st = ir.Add(line=line)
        st.operands = self.operands_until("TO", "GIVING")
        if self.accept("TO"):
            lst = self.parse_arith_list()
            if self.accept("GIVING"):
                st.operands.append(self.single(lst, "after TO"))
                st.giving = True
                st.targets = self.to_targets(self.parse_arith_list())
            else:
                st.targets = self.to_targets(lst)
        else:
            self.expect("GIVING")
            st.giving = True
            st.targets = self.to_targets(self.parse_arith_list())
        return self.parse_size_error(st, "END-ADD")

    def st_subtract(self, line):
        if self.at("CORRESPONDING", "CORR"):
            self.unsupported("SUBTRACT CORRESPONDING", line)
        st = ir.Subtract(line=line)
        st.operands = self.operands_until("FROM")
        self.advance()
        lst = self.parse_arith_list()
        if self.accept("GIVING"):
            st.minuend = self.single(lst, "after FROM")
            st.giving = True
            st.targets = self.to_targets(self.parse_arith_list())
        else:
            st.targets = self.to_targets(lst)
        return self.parse_size_error(st, "END-SUBTRACT")

    def st_multiply(self, line):
        st = ir.Multiply(line=line)
        st.left = self.parse_operand()
        self.expect("BY")
        lst = self.parse_arith_list()
        if self.accept("GIVING"):
            st.right = self.single(lst, "after BY")
            st.giving = True
            st.targets = self.to_targets(self.parse_arith_list())
        else:
            st.targets = self.to_targets(lst)
        return self.parse_size_error(st, "END-MULTIPLY")

    def st_divide(self, line):
        st = ir.Divide(line=line)
        first = self.parse_operand()
        if self.accept("INTO"):
            lst = self.parse_arith_list()
            if self.accept("GIVING"):
                st.dividend = self.single(lst, "after INTO")
                st.divisor = first
                st.giving = True
                st.targets = self.to_targets(self.parse_arith_list())
            else:
                st.divisor = first
                st.targets = self.to_targets(lst)
        else:
            self.expect("BY")
            st.dividend = first
            st.divisor = self.parse_operand()
            self.expect("GIVING")
            st.giving = True
            st.targets = self.to_targets(self.parse_arith_list())
        if self.accept("REMAINDER"):
            if not st.giving or len(st.targets) != 1:
                self.fail("REMAINDER needs GIVING with a single target", line)
            st.remainder = self.parse_ref()
        return self.parse_size_error(st, "END-DIVIDE")

    def st_compute(self, line):
        st = ir.Compute(line=line)
        while self.is_data_name():
            ref = self.parse_ref()
            st.targets.append(ir.ArithTarget(ref=ref, rounded=self.parse_rounded()))
        if not st.targets:
            self.fail("COMPUTE without a target", line)
        if not self.accept_op("="):
            self.expect("EQUAL")
        st.expr = self.parse_expr()
        return self.parse_size_error(st, "END-COMPUTE")

    # ---- control flow
    def st_if(self, line):
        st = ir.If(line=line)
        st.cond = self.parse_condition()
        self.accept("THEN")
        st.then = self.parse_statements()
        if not st.then:
            self.fail(f"IF without statements, found {self.show()}")
        if self.accept("ELSE"):
            st.else_ = self.parse_statements()
            if not st.else_:
                self.fail(f"ELSE without statements, found {self.show()}")
        self.accept("END-IF")
        return st

    def st_evaluate(self, line):
        st = ir.Evaluate(line=line)
        while True:
            st.subjects.append(self.parse_eval_subject())
            if not self.accept("ALSO"):
                break
        if not self.at("WHEN"):
            self.fail(f"expected WHEN, found {self.show()}")
        while self.at("WHEN"):
            wline = self.advance().line
            if self.accept("OTHER"):
                st.other = self.parse_statements()
                break
            clause = ir.WhenClause(line=wline)
            while True:
                alt = []
                for k, subj in enumerate(st.subjects):
                    if k:
                        self.expect("ALSO")
                    alt.append(self.parse_when_object(subj))
                clause.alternatives.append(alt)
                if self.at("WHEN") and self.peek().value != "OTHER":
                    self.advance()
                    continue
                break
            clause.body = self.parse_statements()
            if not clause.body and not self.at("WHEN"):
                self.fail("WHEN without statements", wline)
            st.whens.append(clause)
        self.accept("END-EVALUATE")
        return st

    def parse_eval_subject(self) -> ir.EvalSubject:
        if self.accept("TRUE"):
            return ir.EvalSubject("true")
        if self.accept("FALSE"):
            return ir.EvalSubject("false")
        save = self.pos
        if not self.is_cond_name():
            try:
                e = self.parse_expr()
                if self.at("ALSO", "WHEN"):
                    return ir.EvalSubject("expr", e)
            except ParseError:
                pass
            self.pos = save
        return ir.EvalSubject("cond", self.parse_condition())

    def parse_when_object(self, subj: ir.EvalSubject) -> ir.WhenObject:
        if self.accept("ANY"):
            return ir.WhenObject("any")
        if self.accept("TRUE"):
            return ir.WhenObject("true")
        if self.accept("FALSE"):
            return ir.WhenObject("false")
        if subj.mode == "expr":
            neg = self.accept("NOT")
            if self.at_relop():
                self.unsupported("partial condition in WHEN")
            low = self.parse_expr()
            high = None
            if self.accept("THRU", "THROUGH"):
                high = self.parse_expr()
            return ir.WhenObject("value", low, high, neg)
        return ir.WhenObject("cond", self.parse_condition())

    def st_perform(self, line):
        st = ir.Perform(line=line)
        if self.is_proc_name():
            st.target = self.proc_ref()
            if self.accept("THRU", "THROUGH"):
                st.thru = self.proc_ref()
            self.parse_perform_options(st, inline=False)
            return st
        self.parse_perform_options(st, inline=True)
        st.body = self.parse_statements()
        if not self.accept("END-PERFORM"):
            self.fail(f"expected END-PERFORM, found {self.show()}")
        return st

    def parse_perform_options(self, st: ir.Perform, inline: bool) -> None:
        if self.at("WITH", "TEST"):
            self.accept("WITH")
            self.expect("TEST")
            st.test_after = self.expect("BEFORE", "AFTER").value == "AFTER"
        if self.accept("UNTIL"):
            if self.at("EXIT"):
                self.unsupported("PERFORM UNTIL EXIT")
            st.until = self.parse_condition()
        elif self.accept("VARYING"):
            while True:
                vc = ir.VaryClause()
                vc.var = self.parse_operand()
                if not isinstance(vc.var, (ir.Ref, ir.IndexRef)):
                    self.fail("VARYING needs a data item or index")
                self.expect("FROM")
                vc.start = self.parse_operand()
                if self.accept("BY"):
                    vc.step = self.parse_operand()
                else:
                    vc.step = ir.NumLit("1", 1, 0, False)
                self.expect("UNTIL")
                vc.until = self.parse_condition()
                st.varying.append(vc)
                if not self.accept("AFTER"):
                    break
        elif self.at("FOREVER"):
            self.unsupported("PERFORM FOREVER")
        elif self.at_operand():
            save = self.pos
            times = self.parse_operand()
            if self.accept("TIMES"):
                st.times = times
            elif inline:
                self.fail(f"expected TIMES, found {self.show()}")
            else:
                self.pos = save

    # ---- string handling
    def parse_overflow(self, st, end_word: str):
        for _ in range(2):
            if (self.at("ON") and self.peek().value == "OVERFLOW") or self.at("OVERFLOW"):
                self.accept("ON")
                self.advance()
                st.on_overflow = self.parse_statements()
            elif self.at("NOT") and (self.peek().value == "OVERFLOW" or (
                    self.peek().value == "ON" and self.peek(2).value == "OVERFLOW")):
                self.advance()
                self.accept("ON")
                self.advance()
                st.not_on_overflow = self.parse_statements()
        self.accept(end_word)
        return st

    def st_string(self, line):
        st = ir.StringStmt(line=line)
        pending: list = []
        while not self.at("INTO"):
            if not self.at_operand():
                self.fail(f"expected INTO, found {self.show()}")
            pending.append(self.parse_operand())
            if self.accept("DELIMITED"):
                self.accept("BY")
                delim = None if self.accept("SIZE") else self.parse_operand()
                st.sources += [ir.StringSource(v, delim) for v in pending]
                pending = []
        st.sources += [ir.StringSource(v, None) for v in pending]
        if not st.sources:
            self.fail("STRING without sources", line)
        self.advance()
        st.into = self.parse_ref()
        if self.at("WITH", "POINTER"):
            self.accept("WITH")
            self.expect("POINTER")
            st.pointer = self.parse_ref()
        return self.parse_overflow(st, "END-STRING")

    def st_unstring(self, line):
        st = ir.Unstring(line=line)
        st.source = self.parse_ref()
        if self.accept("DELIMITED"):
            self.accept("BY")
            while True:
                all_ = self.accept("ALL")
                st.delimiters.append(ir.UnstringDelim(self.parse_operand(), all_))
                if not self.accept("OR"):
                    break
        self.expect("INTO")
        while self.is_data_name():
            into = ir.UnstringInto(target=self.parse_ref())
            if self.accept("DELIMITER"):
                self.accept("IN")
                into.delimiter_in = self.parse_ref()
            if self.accept("COUNT"):
                self.accept("IN")
                into.count_in = self.parse_ref()
            st.intos.append(into)
        if not st.intos:
            self.fail("UNSTRING without INTO targets", line)
        if self.at("WITH", "POINTER"):
            self.accept("WITH")
            self.expect("POINTER")
            st.pointer = self.parse_ref()
        if self.accept("TALLYING"):
            self.accept("IN")
            st.tallying = self.parse_ref()
        return self.parse_overflow(st, "END-UNSTRING")

    def parse_bound(self) -> ir.InspectBound:
        b = ir.InspectBound()
        while self.at("BEFORE", "AFTER"):
            w = self.advance().value
            self.accept("INITIAL")
            v = self.parse_operand()
            if w == "BEFORE":
                b.before = v
            else:
                b.after = v
        return b

    def _counter_ahead(self) -> bool:
        """Is the current token the start of ``identifier FOR``?"""
        if not self.is_data_name():
            return False
        save = self.pos
        try:
            self.parse_ref()
            return self.at("FOR")
        except ParseError:
            return False
        finally:
            self.pos = save

    def st_inspect(self, line):
        st = ir.Inspect(line=line)
        st.target = self.parse_ref()
        if self.accept("TALLYING"):
            while self._counter_ahead():
                counter = self.parse_ref()
                self.expect("FOR")
                while self.at("CHARACTERS", "ALL", "LEADING", "TRAILING"):
                    mode = self.advance().value
                    if mode == "CHARACTERS":
                        st.tallying.append(ir.InspectTally(counter, mode, None,
                                                           self.parse_bound()))
                        continue
                    n = 0
                    while self.at_operand() and not self._counter_ahead() \
                            and not self.at("ALL"):
                        v = self.parse_operand()
                        st.tallying.append(ir.InspectTally(counter, mode, v,
                                                           self.parse_bound()))
                        n += 1
                    if not n:
                        self.fail(f"expected a value after {mode}")
            if not st.tallying:
                self.fail("INSPECT TALLYING without a FOR phrase", line)
        if self.accept("REPLACING"):
            while self.at("CHARACTERS", "ALL", "LEADING", "FIRST", "TRAILING"):
                mode = self.advance().value
                if mode == "CHARACTERS":
                    self.expect("BY")
                    by = self.parse_operand()
                    st.replacing.append(ir.InspectReplace(mode, None, by,
                                                          self.parse_bound()))
                    continue
                n = 0
                while (self.at_operand() and not self.at("ALL")) or \
                        (self.at("ALL") and n == 0):
                    v = self.parse_operand()
                    self.expect("BY")
                    by = self.parse_operand()
                    st.replacing.append(ir.InspectReplace(mode, v, by,
                                                          self.parse_bound()))
                    n += 1
                if not n:
                    self.fail(f"expected a value after {mode}")
            if not st.replacing:
                self.fail("INSPECT REPLACING without phrases", line)
        if self.accept("CONVERTING"):
            if st.tallying or st.replacing:
                self.fail("CONVERTING cannot be combined with TALLYING/REPLACING", line)
            src = self.parse_operand()
            self.expect("TO")
            to = self.parse_operand()
            st.converting = ir.InspectConvert(src, to, self.parse_bound())
        if not (st.tallying or st.replacing or st.converting):
            self.fail("INSPECT needs TALLYING, REPLACING or CONVERTING", line)
        return st

    # ---- files
    def file_name(self) -> str:
        t = self.tok
        if t.kind != WORD or t.value not in self.files:
            self.fail(f"expected a file name, found {self.show()}")
        self.advance()
        return t.value

    def st_open(self, line):
        st = ir.Open(line=line)
        while self.at("INPUT", "OUTPUT", "EXTEND", "I-O"):
            mode = self.advance().value
            if mode == "I-O":
                self.unsupported("OPEN I-O", line)
            n = 0
            while self.tok.kind == WORD and self.tok.value in self.files:
                st.files.append(ir.OpenSpec(mode, self.advance().value))
                n += 1
            if not n:
                self.fail(f"expected a file name, found {self.show()}")
        if not st.files:
            self.fail(f"expected INPUT, OUTPUT or EXTEND, found {self.show()}")
        return st

    def st_close(self, line):
        st = ir.Close(line=line)
        while self.tok.kind == WORD and self.tok.value in self.files:
            st.files.append(self.advance().value)
            if self.at("WITH", "LOCK", "REEL", "UNIT", "NO"):
                self.unsupported("CLOSE ... " + self.tok.value, line)
        if not st.files:
            self.fail(f"expected a file name, found {self.show()}")
        return st

    def st_read(self, line):
        st = ir.Read(line=line)
        st.file = self.file_name()
        self.accept("NEXT")
        self.accept("RECORD")
        if self.accept("INTO"):
            st.into = self.parse_ref()
        if self.at("KEY", "INVALID", "WITH", "IGNORING"):
            self.unsupported("READ ... " + self.tok.value, line)
        for _ in range(2):
            if (self.at("AT") and self.peek().value == "END") or self.at("END"):
                self.accept("AT")
                self.advance()
                st.at_end = self.parse_statements()
            elif self.at("NOT") and (self.peek().value == "END" or (
                    self.peek().value == "AT" and self.peek(2).value == "END")):
                self.advance()
                self.accept("AT")
                self.advance()
                st.not_at_end = self.parse_statements()
        if self.at("INVALID") or (self.at("NOT") and self.peek().value == "INVALID"):
            self.unsupported("READ ... INVALID KEY", line)
        self.accept("END-READ")
        return st

    def st_write(self, line):
        st = ir.Write(line=line)
        st.record = self.parse_ref()
        it = self.prog.items[st.record.item]
        if it.parent is not None or it.file is None:
            self.fail(f"WRITE operand {it.name} is not a file record", line)
        st.file = it.file
        if self.accept("FROM"):
            st.from_ = self.parse_operand()
        if self.at("BEFORE", "AFTER"):
            self.unsupported("WRITE ... ADVANCING", line)
        if self.at("INVALID") or (self.at("NOT") and self.peek().value == "INVALID"):
            self.unsupported("WRITE ... INVALID KEY", line)
        self.accept("END-WRITE")
        return st

    def st_search(self, line):
        st = ir.Search(line=line)
        st.all = self.accept("ALL")
        st.table = self.parse_ref(subs_optional=True)
        tbl = self.prog.items[st.table.item]
        if not tbl.occurs:
            self.fail(f"SEARCH operand {tbl.name} has no OCCURS", line)
        if not tbl.indexes:
            self.fail(f"SEARCH operand {tbl.name} has no INDEXED BY", line)
        if st.all and not tbl.keys:
            self.fail(f"SEARCH ALL operand {tbl.name} has no KEY", line)
        if self.accept("VARYING"):
            if st.all:
                self.fail("SEARCH ALL cannot have VARYING", line)
            st.varying = self.parse_operand()
        if (self.at("AT") and self.peek().value == "END") or self.at("END"):
            self.accept("AT")
            self.advance()
            st.at_end = self.parse_statements()
        while self.accept("WHEN"):
            cond = self.parse_condition()
            body = self.parse_statements()
            if not body:
                self.fail("SEARCH WHEN without statements", line)
            st.whens.append(ir.SearchWhen(cond, body))
        if not st.whens:
            self.fail("SEARCH without WHEN", line)
        if st.all and len(st.whens) != 1:
            self.fail("SEARCH ALL takes exactly one WHEN", line)
        self.accept("END-SEARCH")
        return st


def parse_source(text: str, name: str = "") -> ir.Program:
    """Parse fixed-format COBOL source text into an IR Program."""
    return Parser(text, name).parse_program()


def parse_file(path) -> ir.Program:
    """Parse a COBOL source file (bytes are read as latin-1: 1 char == 1 byte)."""
    import os
    with open(path, "rb") as f:
        text = f.read().decode("latin-1")
    return parse_source(text.replace("\r\n", "\n"), os.path.basename(os.fspath(path)))
