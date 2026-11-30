"""Stdlib (ast) fallback checks for migrated Python.

These run always, so that something is checked even when bandit / semgrep are not installed.
They cover the most important patterns only and are deliberately simple: syntactic matching
plus a flow-insensitive, per-function taint set for path traversal.
"""
from __future__ import annotations

import ast
import re

from ._names import is_money_name, is_placeholder_secret, is_sensitive_name
from .model import Rule, SastFinding

TOOL = "toride-python"

RULES: dict[str, Rule] = {r.id: r for r in [
    Rule("PY-CMD-001", "CWE-78", "high", "シェル経由のコマンド実行に、リテラルでない文字列を渡している"),
    Rule("PY-CMD-002", "CWE-78", "low", "シェル経由で固定のコマンドを実行している"),
    Rule("PY-EVAL-001", "CWE-95", "high", "eval / exec / compile に、リテラルでない文字列を渡している"),
    Rule("PY-SQL-001", "CWE-89", "high", "SQL 文を文字列の連結・書式化で組み立てている"),
    Rule("PY-PATH-001", "CWE-22", "medium", "入力から作ったパスを、正規化・確認なしでファイル操作に渡している"),
    Rule("PY-DESER-001", "CWE-502", "medium", "pickle / marshal / shelve / 安全でない yaml.load でデータを復元している"),
    Rule("PY-HASH-001", "CWE-327", "medium", "弱いハッシュ（MD5 / SHA-1）を使っている"),
    Rule("PY-RAND-001", "CWE-330", "medium", "秘密らしい値を random モジュールで作っている"),
    Rule("PY-CRED-001", "CWE-798", "medium", "パスワード・鍵らしい名前に、リテラルの値が書かれている"),
    Rule("PY-XXE-001", "CWE-611", "medium", "外部実体を止めていない標準 XML パーサで読み込んでいる"),
    Rule("PY-TMP-001", "CWE-377", "medium", "tempfile.mktemp（競合に弱い）を使っている"),
    Rule("PY-TMP-002", "CWE-377", "low", "/tmp などの固定パスを使っている"),
    Rule("PY-LOG-001", "CWE-532", "medium", "パスワード・鍵らしい名前の値を表示・ログ出力している"),
    Rule("PY-FLOAT-001", "CWE-1339", "info", "金額らしい値を float で扱っている（COBOL の固定小数点と結果が変わりうる）"),
]}

_SQL_TEXT = re.compile(r"(?is)^\s*(select\b.+\bfrom\b|insert\s+into\b|update\b.+\bset\b|delete\s+from\b)")
_SHELL_FUNCS = {"os.system", "os.popen", "subprocess.getoutput", "subprocess.getstatusoutput",
                "commands.getoutput", "popen2.popen2"}
_SUBPROCESS_FUNCS = {"subprocess.run", "subprocess.call", "subprocess.check_call",
                     "subprocess.check_output", "subprocess.Popen"}
_DESER_FUNCS = {"pickle.load", "pickle.loads", "pickle.Unpickler", "cPickle.load", "cPickle.loads",
                "_pickle.load", "_pickle.loads", "dill.load", "dill.loads", "marshal.load",
                "marshal.loads", "shelve.open", "jsonpickle.decode"}
_XML_FUNCS = {"xml.etree.ElementTree.parse", "xml.etree.ElementTree.fromstring",
              "xml.etree.ElementTree.iterparse", "xml.etree.ElementTree.XML",
              "xml.etree.cElementTree.parse", "xml.etree.cElementTree.fromstring",
              "xml.dom.minidom.parse", "xml.dom.minidom.parseString", "xml.dom.pulldom.parse",
              "xml.dom.pulldom.parseString", "xml.sax.parse", "xml.sax.parseString",
              "xml.sax.make_parser", "lxml.etree.parse", "lxml.etree.fromstring"}
_PATH_SINKS = {"open", "io.open", "os.open", "os.remove", "os.unlink", "os.rmdir", "os.mkdir",
               "os.makedirs", "os.rename", "os.replace", "os.listdir", "shutil.copy",
               "shutil.copyfile", "shutil.copy2", "shutil.move", "shutil.rmtree", "codecs.open",
               "pathlib.Path", "pathlib.PurePath"}
_PATH_METHOD_SINKS = {"joinpath"}
_PATH_SANITIZERS = {"os.path.basename", "os.path.realpath", "os.path.abspath", "os.path.normpath",
                    "os.path.commonpath", "werkzeug.utils.secure_filename", "int", "float", "len",
                    "decimal.Decimal"}
_PATH_SANITIZER_ATTRS = {"resolve", "is_relative_to", "relative_to", "isdigit", "isalnum", "isalpha"}
_INPUT_FUNCS = {"input", "raw_input", "os.getenv", "os.environ.get", "sys.stdin.readline",
                "sys.stdin.read", "sys.stdin.buffer.readline", "sys.stdin.buffer.read"}
_INPUT_METHODS = {"readline", "readlines"}          # e.g. the `stdin` argument of run()
_LOG_FUNCS = {"print", "pprint.pprint"}
_LOG_ATTRS = {"debug", "info", "warning", "warn", "error", "critical", "exception", "log",
              "display", "println"}
_STREAMISH = re.compile(r"(?i)(std)?(out|err)|log|console")
_RANDOM_FUNCS = {"random", "randint", "randrange", "choice", "choices", "getrandbits", "sample",
                 "uniform", "randbytes", "shuffle"}
_IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\Z")


def _is_const_str(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes))


def _is_literal(node: ast.AST) -> bool:
    """True if the expression is built from constants only."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.List, ast.Tuple)):
        return all(_is_literal(e) for e in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_literal(node.left) and _is_literal(node.right)
    if isinstance(node, ast.JoinedStr):
        return all(isinstance(v, ast.Constant) for v in node.values)
    return False


def _const_text(node: ast.AST) -> str:
    """Concatenation of the constant string parts of an expression."""
    parts = []
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            parts.append((getattr(n, "lineno", 0), getattr(n, "col_offset", 0), n.value))
    return "".join(p[2] for p in sorted(parts))


class _Scanner(ast.NodeVisitor):
    def __init__(self, tree: ast.AST, filename: str, lines: list[str]) -> None:
        self.filename = filename
        self.lines = lines
        self.out: list[SastFinding] = []
        self.aliases: dict[str, str] = {}
        self.seen: set[tuple[str, int]] = set()
        self._sql_done: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.aliases[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                for a in node.names:
                    self.aliases[a.asname or a.name] = f"{node.module}.{a.name}"
        self.tainted: set[str] = set()
        self.scope: ast.AST = tree
        self.scope_guarded = False

    # -- helpers -----------------------------------------------------------------------------
    def emit(self, rule_id: str, node: ast.AST, detail: str = "", severity: str | None = None) -> None:
        line = getattr(node, "lineno", 1)
        if (rule_id, line) in self.seen:
            return
        self.seen.add((rule_id, line))
        snippet = self.lines[line - 1] if 1 <= line <= len(self.lines) else ""
        self.out.append(RULES[rule_id].finding(TOOL, self.filename, line, snippet, detail, severity,
                                               end_line=getattr(node, "end_lineno", 0) or 0))

    def qualname(self, node: ast.AST) -> str:
        """Dotted name of a call target with import aliases resolved ('' if not a plain name)."""
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return ""
        head = self.aliases.get(node.id, node.id)
        return ".".join([head, *reversed(parts)])

    # -- taint (per function / module body, flow-insensitive) -----------------------------------
    def _is_source(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Call):
            q = self.qualname(node.func)
            if q in _INPUT_FUNCS:
                return True
            if isinstance(node.func, ast.Attribute) and node.func.attr in _INPUT_METHODS:
                return True
        if isinstance(node, ast.Subscript) and self.qualname(node.value) in ("sys.argv", "os.environ"):
            return True
        if isinstance(node, ast.Attribute) and self.qualname(node) == "sys.argv":
            return True
        return False

    def _is_sanitizer(self, node: ast.AST) -> bool:
        if not isinstance(node, ast.Call):
            return False
        if self.qualname(node.func) in _PATH_SANITIZERS:
            return True
        return isinstance(node.func, ast.Attribute) and node.func.attr in _PATH_SANITIZER_ATTRS

    def is_tainted(self, node: ast.AST) -> bool:
        if self._is_sanitizer(node):
            return False
        if self._is_source(node):
            return True
        if isinstance(node, ast.Name):
            return node.id in self.tainted
        return any(self.is_tainted(c) for c in ast.iter_child_nodes(node))

    def _scope_nodes(self, scope: ast.AST):
        """Nodes of this scope, not descending into nested function / class bodies."""
        stack = list(ast.iter_child_nodes(scope))
        while stack:
            n = stack.pop()
            yield n
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                stack.extend(ast.iter_child_nodes(n))

    def _enter_scope(self, scope: ast.AST) -> tuple[set[str], ast.AST, bool]:
        saved = (self.tainted, self.scope, self.scope_guarded)
        self.scope = scope
        self.tainted = set()
        nodes = list(self._scope_nodes(scope))
        changed = True
        while changed:
            changed = False
            for n in nodes:
                targets: list[ast.AST] = []
                value: ast.AST | None = None
                if isinstance(n, ast.Assign):
                    targets, value = n.targets, n.value
                elif isinstance(n, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and n.value is not None:
                    targets, value = [n.target], n.value
                elif isinstance(n, (ast.For, ast.comprehension)):
                    targets, value = [n.target], n.iter
                elif isinstance(n, ast.withitem) and n.optional_vars is not None:
                    targets, value = [n.optional_vars], n.context_expr
                if value is None or not self.is_tainted(value):
                    continue
                for t in targets:
                    for name in ast.walk(t):
                        if isinstance(name, ast.Name) and name.id not in self.tainted:
                            self.tainted.add(name.id)
                            changed = True
        # a containment check anywhere in the scope counts as "normalised and checked"
        self.scope_guarded = any(
            isinstance(n, ast.Call) and (
                self.qualname(n.func) == "os.path.commonpath"
                or (isinstance(n.func, ast.Attribute) and n.func.attr in ("is_relative_to", "relative_to")))
            for n in nodes)
        return saved

    def _leave_scope(self, saved: tuple[set[str], ast.AST, bool]) -> None:
        self.tainted, self.scope, self.scope_guarded = saved

    def scan(self, tree: ast.AST) -> list[SastFinding]:
        saved = self._enter_scope(tree)
        self.generic_visit(tree)
        self._leave_scope(saved)
        return sorted(self.out, key=lambda f: (f.line, f.rule_id))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_default_credentials(node)
        saved = self._enter_scope(node)
        self.generic_visit(node)
        self._leave_scope(saved)

    visit_AsyncFunctionDef = visit_FunctionDef   # type: ignore[assignment]

    # -- SQL built by formatting ---------------------------------------------------------------
    def _check_sql(self, node: ast.AST) -> bool:
        dynamic = False
        if isinstance(node, ast.JoinedStr):
            dynamic = any(isinstance(v, ast.FormattedValue) for v in node.values)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
            dynamic = not _is_literal(node)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "format" and (node.args or node.keywords):
            dynamic = True
        if dynamic and _SQL_TEXT.search(_const_text(node)):
            self.emit("PY-SQL-001", node)
            for sub in ast.walk(node):
                self._sql_done.add(id(sub))
            return True
        return False

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        if id(node) not in self._sql_done:
            self._check_sql(node)
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if id(node) not in self._sql_done:
            self._check_sql(node)
        self.generic_visit(node)

    # -- assignments: credentials, float money -------------------------------------------------
    def _target_names(self, target: ast.AST) -> list[str]:
        if isinstance(target, ast.Name):
            return [target.id]
        if isinstance(target, ast.Attribute):
            return [target.attr]
        if isinstance(target, ast.Subscript) and _is_const_str(target.slice):
            return [str(target.slice.value)]            # type: ignore[attr-defined]
        return []

    def _check_assign(self, node: ast.AST, targets: list[ast.AST], value: ast.AST | None) -> None:
        if value is None:
            return
        names = [n for t in targets for n in self._target_names(t)]
        if isinstance(value, ast.Constant) and isinstance(value.value, (str, bytes)):
            text = value.value if isinstance(value.value, str) else value.value.decode("latin-1")
            if not is_placeholder_secret(text) and any(is_sensitive_name(n) for n in names):
                self.emit("PY-CRED-001", node, next(n for n in names if is_sensitive_name(n)))
        if any(is_money_name(n) for n in names):
            uses_float = any(
                (isinstance(n, ast.Constant) and isinstance(n.value, float))
                or (isinstance(n, ast.Call) and self.qualname(n.func) == "float")
                for n in ast.walk(value))
            if uses_float:
                self.emit("PY-FLOAT-001", node, next(n for n in names if is_money_name(n)))
        if any(is_sensitive_name(n) for n in names):
            for n in ast.walk(value):
                if isinstance(n, ast.Call):
                    q = self.qualname(n.func)
                    if q.startswith("random.") and q.split(".")[-1] in _RANDOM_FUNCS:
                        self.emit("PY-RAND-001", n)

    def visit_Assign(self, node: ast.Assign) -> None:
        self._check_assign(node, node.targets, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._check_assign(node, [node.target], node.value)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._check_assign(node, [node.target], node.value)
        self.generic_visit(node)

    def _check_default_credentials(self, node: ast.FunctionDef) -> None:
        args = node.args
        pos = args.posonlyargs + args.args
        pairs = list(zip(pos[len(pos) - len(args.defaults):], args.defaults))
        pairs += [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None]
        for arg, default in pairs:
            if _is_const_str(default) and is_sensitive_name(arg.arg) \
                    and not is_placeholder_secret(str(default.value)):       # type: ignore[attr-defined]
                self.emit("PY-CRED-001", default, arg.arg)

    def visit_Compare(self, node: ast.Compare) -> None:
        sides = [node.left, *node.comparators]
        if any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
            lits = [s for s in sides if _is_const_str(s) and not is_placeholder_secret(str(s.value))]  # type: ignore[attr-defined]
            named = [n for s in sides if not _is_const_str(s) for n in self._mentioned_names(s)
                     if is_sensitive_name(n)]
            if lits and named:
                self.emit("PY-CRED-001", node, named[0])
        self.generic_visit(node)

    # -- calls ---------------------------------------------------------------------------------
    def _mentioned_names(self, node: ast.AST, top: bool = True) -> list[str]:
        """Identifier-like things an expression refers to: names, attributes, constant string
        keys (x["WS-PASSWORD"], st.get("WS-PASSWORD")). A bare string argument is a label, not a
        reference, so top-level constants are ignored."""
        out: list[str] = []
        if isinstance(node, ast.Name):
            out.append(node.id)
        elif isinstance(node, ast.Attribute):
            out.append(node.attr)
            out += self._mentioned_names(node.value, False)
        elif isinstance(node, ast.Subscript):
            if _is_const_str(node.slice):
                out.append(str(node.slice.value))          # type: ignore[attr-defined]
            else:
                out += self._mentioned_names(node.slice, False)
            out += self._mentioned_names(node.value, False)
        elif isinstance(node, ast.Call):
            out += self._mentioned_names(node.func, False)
            for a in [*node.args, *(k.value for k in node.keywords)]:
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    if _IDENT.match(a.value):
                        out.append(a.value)
                else:
                    out += self._mentioned_names(a, False)
        elif isinstance(node, ast.Constant):
            pass
        else:
            for c in ast.iter_child_nodes(node):
                out += self._mentioned_names(c, False)
        return out

    def visit_Call(self, node: ast.Call) -> None:
        q = self.qualname(node.func)
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
        args = node.args
        kw = {k.arg: k.value for k in node.keywords if k.arg}

        # command execution
        if q in _SHELL_FUNCS and args:
            self.emit("PY-CMD-002" if _is_literal(args[0]) else "PY-CMD-001", node)
        elif q in _SUBPROCESS_FUNCS:
            shell = kw.get("shell")
            if shell is not None and not (isinstance(shell, ast.Constant) and not shell.value):
                cmd = args[0] if args else kw.get("args")
                if cmd is not None:
                    self.emit("PY-CMD-002" if _is_literal(cmd) else "PY-CMD-001", node)

        # eval / exec
        if q in ("eval", "exec", "compile", "builtins.eval", "builtins.exec") and args \
                and not _is_literal(args[0]):
            self.emit("PY-EVAL-001", node)

        # SQL passed straight to execute()
        if attr in ("execute", "executemany", "executescript") and args and id(args[0]) not in self._sql_done:
            self._check_sql(args[0])
        if attr == "format" and id(node) not in self._sql_done:
            self._check_sql(node)

        # deserialisation
        if q in _DESER_FUNCS:
            self.emit("PY-DESER-001", node, q)
        elif q in ("yaml.load", "yaml.load_all", "yaml.unsafe_load"):
            loader = kw.get("Loader") or (args[1] if len(args) > 1 else None)
            loader_name = self.qualname(loader) if loader is not None else ""
            if q == "yaml.unsafe_load" or "Safe" not in loader_name:
                self.emit("PY-DESER-001", node, q)

        # weak hash
        if q in ("hashlib.md5", "hashlib.sha1"):
            if not (isinstance(kw.get("usedforsecurity"), ast.Constant) and kw["usedforsecurity"].value is False):
                self.emit("PY-HASH-001", node, q)
        elif q == "hashlib.new" and args and _is_const_str(args[0]) \
                and str(args[0].value).lower().replace("-", "") in ("md5", "sha1", "md4"):   # type: ignore[attr-defined]
            self.emit("PY-HASH-001", node, str(args[0].value))                              # type: ignore[attr-defined]

        # XML
        if q in _XML_FUNCS:
            self.emit("PY-XXE-001", node, q)

        # temp files
        if q == "tempfile.mktemp":
            self.emit("PY-TMP-001", node)
        if q in ("open", "io.open", "os.open") and args and _is_const_str(args[0]) \
                and re.match(r"(/var)?/tmp/|/dev/shm/", str(args[0].value)):               # type: ignore[attr-defined]
            self.emit("PY-TMP-002", node)

        # path traversal
        is_path_sink = q in _PATH_SINKS or attr in _PATH_METHOD_SINKS
        if is_path_sink and not self.scope_guarded:
            path_args = list(args[:2] if q in ("os.rename", "os.replace", "shutil.copy", "shutil.copyfile",
                                               "shutil.copy2", "shutil.move") else args[:1])
            if attr in _PATH_METHOD_SINKS or q in ("pathlib.Path", "pathlib.PurePath"):
                path_args = list(args)
            if "file" in kw:
                path_args.append(kw["file"])
            if any(self.is_tainted(a) for a in path_args):
                self.emit("PY-PATH-001", node)

        # logging of sensitive names
        is_log = q in _LOG_FUNCS or attr in _LOG_ATTRS or (
            attr in ("write", "writelines") and isinstance(node.func, ast.Attribute)
            and _STREAMISH.search(self.qualname(node.func.value) or ""))
        if is_log:
            named = [n for a in [*args, *kw.values()] for n in self._mentioned_names(a)
                     if is_sensitive_name(n)]
            if named:
                self.emit("PY-LOG-001", node, named[0])

        # credentials passed as keyword literals: connect(password="...")
        for name, value in kw.items():
            if _is_const_str(value) and is_sensitive_name(name) \
                    and not is_placeholder_secret(str(value.value)):                        # type: ignore[attr-defined]
                self.emit("PY-CRED-001", value, name)

        self.generic_visit(node)


def scan_source(source: str, filename: str = "<python>") -> list[SastFinding]:
    """Run every fallback rule on one module. Raises SyntaxError if the source does not parse."""
    tree = ast.parse(source, filename=filename)
    return _Scanner(tree, filename, source.splitlines()).scan(tree)


def scan_file(path: str) -> list[SastFinding]:
    with open(path, "rb") as fh:
        data = fh.read()
    return scan_source(data.decode("utf-8", errors="replace"), path)
