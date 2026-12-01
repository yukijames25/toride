"""Stdlib (regex) fallback checks for migrated Java.

Java has no parser in the Python standard library, so these are regular expressions over the
source with comments blanked out. They are intentionally coarse: file-wide, flow-insensitive
taint; "is there a normalise + startsWith check anywhere in this file" as the only sanitiser
test. semgrep (when installed) is the more precise engine; this exists so that the main cases
are still caught without it.
"""
from __future__ import annotations

import re

from ._names import is_money_name, is_placeholder_secret, is_sensitive_name
from .model import Rule, SastFinding

TOOL = "toride-java"

RULES: dict[str, Rule] = {r.id: r for r in [
    Rule("JAVA-CMD-001", "CWE-78", "high", "Runtime.exec / ProcessBuilder に、連結した・リテラルでない文字列を渡している"),
    Rule("JAVA-CMD-002", "CWE-78", "low", "Runtime.exec / ProcessBuilder で固定のコマンドを実行している"),
    Rule("JAVA-EVAL-001", "CWE-95", "high", "ScriptEngine などで、リテラルでない文字列をコードとして実行している"),
    Rule("JAVA-SQL-001", "CWE-89", "high", "SQL 文を文字列の連結・書式化で組み立てている"),
    Rule("JAVA-PATH-001", "CWE-22", "medium", "入力から作ったパスを、正規化・確認なしでファイル操作に渡している"),
    Rule("JAVA-DESER-001", "CWE-502", "medium", "ObjectInputStream / XMLDecoder でオブジェクトを復元している"),
    Rule("JAVA-HASH-001", "CWE-327", "medium", "弱いハッシュ・暗号（MD5 / SHA-1 / DES / ECB）を使っている"),
    Rule("JAVA-RAND-001", "CWE-330", "medium", "秘密らしい値を java.util.Random / Math.random で作っている"),
    Rule("JAVA-CRED-001", "CWE-798", "medium", "パスワード・鍵らしい名前に、リテラルの値が書かれている"),
    Rule("JAVA-XXE-001", "CWE-611", "medium", "外部実体・DTD を止めていない XML パーサを使っている"),
    Rule("JAVA-TMP-001", "CWE-377", "low", "File.createTempFile や /tmp の固定パスを使っている"),
    Rule("JAVA-LOG-001", "CWE-532", "medium", "パスワード・鍵らしい名前の値を表示・ログ出力している"),
    Rule("JAVA-FLOAT-001", "CWE-1339", "info", "金額らしい値を double / float で扱っている（COBOL の固定小数点と結果が変わりうる）"),
]}

_STRING = r'"(?:[^"\\\n]|\\.)*"'
_STRING_RE = re.compile(_STRING)
_SQL_TEXT = re.compile(r"(?is)^\s*(select\b.+\bfrom\b|insert\s+into\b|update\b.+\bset\b|delete\s+from\b)")
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_KEYWORDS = {"new", "null", "true", "false", "this", "String", "int", "long", "char", "byte", "final",
             "return", "Object", "var"}
_SOURCES = re.compile(
    r"\.\s*(readLine|nextLine|next|readAllBytes|readAllLines|getParameter|getHeader|readPassword)\s*\("
    r"|\bargs\s*\[|System\s*\.\s*(getenv|getProperty)\s*\(|\bnew\s+String\s*\(\s*\w*[bB]uf")
_NOT_TAINTING = re.compile(
    r"\.\s*getFileName\s*\(|Integer\s*\.\s*parseInt|Long\s*\.\s*parseLong|new\s+BigDecimal|"
    r"Double\s*\.\s*parseDouble|\.\s*length\s*\(|\.\s*equals\s*\(|\.\s*isEmpty\s*\(")
_PATH_GUARD = re.compile(r"\.\s*(normalize|getCanonicalPath|getCanonicalFile|toRealPath)\s*\(")
_PATH_SINK = re.compile(
    r"\bnew\s+(?:[\w.]+\.)?(File|FileInputStream|FileOutputStream|FileReader|FileWriter|RandomAccessFile)\s*\("
    r"|\b(Paths\s*\.\s*get|Path\s*\.\s*of)\s*\(|\.\s*(resolve|resolveSibling)\s*\(")
_EXEC_SINK = re.compile(r"\bgetRuntime\s*\(\s*\)\s*\.\s*exec\s*\(|\bnew\s+(?:[\w.]+\.)?ProcessBuilder\s*\(|\.\s*command\s*\(")
_XML_FACTORY = re.compile(
    r"\b(DocumentBuilderFactory|SAXParserFactory|XMLInputFactory|TransformerFactory|SchemaFactory)"
    r"\s*\.\s*newInstance\s*\(|\bnew\s+(?:[\w.]+\.)?(SAXReader|SAXBuilder)\s*\(|XMLReaderFactory\s*\.\s*createXMLReader\s*\(")
_XML_HARDENED = re.compile(
    r"disallow-doctype-decl|external-general-entities|FEATURE_SECURE_PROCESSING|ACCESS_EXTERNAL_DTD|"
    r"SUPPORT_DTD|IS_SUPPORTING_EXTERNAL_ENTITIES|setExpandEntityReferences\s*\(\s*false")
_LOG_CALL = re.compile(
    r"\b(?:System\s*\.\s*(?:out|err)|[\w$]*(?:[oO]ut|[eE]rr|[lL]og|LOG|[lL]ogger|LOGGER|[cC]onsole)[\w$]*)"
    r"\s*\.\s*(?:print|println|printf|format|write|info|debug|warn|warning|error|trace|fine|finer|"
    r"finest|severe|config|log|display)\s*\(")
_WEAK_ALGO = re.compile(
    r"\b(?:MessageDigest|Cipher|KeyGenerator|SecretKeyFactory|Mac)\s*\.\s*getInstance\s*\(\s*\"("
    r"MD2|MD4|MD5|SHA-?1|DES(?:/[^\"]*)?|DESede(?:/[^\"]*)?|RC2|RC4|ARCFOUR|[^\"]*/ECB/[^\"]*|HmacMD5)\"", re.I)


def blank_comments(source: str) -> str:
    """Replace comments with spaces (newlines kept, string / char literals untouched)."""
    out = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == '"' and source.startswith('"""', i):
            j = source.find('"""', i + 3)
            j = n if j < 0 else j + 3
            out.append(source[i:j])
            i = j
        elif ch in "\"'":
            j = i + 1
            while j < n and source[j] != ch and source[j] != "\n":
                j += 2 if source[j] == "\\" else 1
            out.append(source[i:j + 1])
            i = j + 1
        elif ch == "/" and nxt == "/":
            j = source.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif ch == "/" and nxt == "*":
            j = source.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(c if c == "\n" else " " for c in source[i:j]))
            i = j
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def mask_strings(text: str) -> str:
    """Blank the *contents* of string literals (same length, quotes kept) so that code-shaped
    text inside a literal is never taken for code. Offsets stay valid for the original text."""
    return _STRING_RE.sub(lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', text)


def _args(text: str, open_idx: int) -> str:
    """Text between the parenthesis at ``open_idx`` and its match (strings respected)."""
    depth, i, n = 0, open_idx, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            m = _STRING_RE.match(text, i)
            i = m.end() if m else i + 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i]
        i += 1
    return text[open_idx + 1:]


def _outside_strings(text: str) -> str:
    return _STRING_RE.sub('""', text)


def _idents(text: str) -> list[str]:
    return [m.group(0) for m in _IDENT.finditer(_outside_strings(text))]


def _is_literal_only(arg: str) -> bool:
    return not [i for i in _idents(arg) if i not in _KEYWORDS]


def _has_concat(arg: str) -> bool:
    bare = _outside_strings(arg)
    return bool(re.search(r'""\s*\+\s*[\w(]|[\w)\]]\s*\+\s*""', bare)) or ".concat(" in bare \
        or "String.format" in bare or ".formatted(" in bare


def _statement_around(text: str, idx: int) -> str:
    start = max(text.rfind(";", 0, idx), text.rfind("{", 0, idx), text.rfind("}", 0, idx)) + 1
    end = text.find(";", idx)
    return text[start:len(text) if end < 0 else end]


def _tainted_names(text: str) -> set[str]:
    tainted: set[str] = set()
    assigns = [(m.group(1), m.group(2)) for m in
               re.finditer(r"\b([A-Za-z_$][\w$]*)\s*(?<![=!<>+\-*/])=(?!=)\s*([^;]+)", text)]
    changed = True
    while changed:
        changed = False
        for name, rhs in assigns:
            if name in tainted or _NOT_TAINTING.search(rhs):
                continue
            if _SOURCES.search(rhs) or any(i in tainted for i in _idents(rhs)):
                tainted.add(name)
                changed = True
    return tainted


def scan_source(source: str, filename: str = "<java>") -> list[SastFinding]:
    """Run every fallback rule on one Java source text."""
    text = blank_comments(source)       # comments blanked; used to read arguments and literals
    text = text.replace("'\"'", "' '").replace("'\\\"'", "'  '")    # char literals holding a quote
    code = mask_strings(text)           # literals blanked too; used to locate calls
    lines = source.splitlines()
    out: list[SastFinding] = []
    seen: set[tuple[str, int]] = set()

    def line_of(idx: int) -> int:
        return text.count("\n", 0, idx) + 1

    def emit(rule_id: str, idx: int, detail: str = "", severity: str | None = None) -> None:
        line = line_of(idx)
        if (rule_id, line) in seen:
            return
        seen.add((rule_id, line))
        snippet = lines[line - 1] if 1 <= line <= len(lines) else ""
        out.append(RULES[rule_id].finding(TOOL, filename, line, snippet, detail, severity))

    tainted = _tainted_names(code)

    def is_tainted(arg: str) -> bool:
        if _NOT_TAINTING.search(arg):
            return False
        return bool(_SOURCES.search(arg)) or any(i in tainted for i in _idents(arg))

    # -- command execution ----------------------------------------------------------------------
    for m in _EXEC_SINK.finditer(code):
        if m.group(0).lstrip().startswith(".") and "ProcessBuilder" not in code:
            continue                                  # .command( on something that is not a ProcessBuilder
        arg = _args(text, m.end() - 1)
        if not arg.strip():
            continue
        if _is_literal_only(arg):
            emit("JAVA-CMD-002", m.start())
        elif _has_concat(arg) or is_tainted(arg):
            emit("JAVA-CMD-001", m.start())
        else:
            emit("JAVA-CMD-001", m.start(), "引数がリテラルではない", "medium")

    # -- eval -----------------------------------------------------------------------------------
    if re.search(r"\bScriptEngine|\bGroovyShell\b|\bJexl|\bSpelExpressionParser\b|\bOgnl\b", code):
        for m in re.finditer(r"\.\s*(eval|evaluate|parseExpression)\s*\(", code):
            arg = _args(text, m.end() - 1)
            if arg.strip() and not _is_literal_only(arg):
                emit("JAVA-EVAL-001", m.start())

    # -- SQL ------------------------------------------------------------------------------------
    for m in _STRING_RE.finditer(text):
        lit = m.group(0)[1:-1]
        if not _SQL_TEXT.search(lit):
            continue
        after = text[m.end():m.end() + 80]
        before = text[max(0, m.start() - 40):m.start()]
        dynamic = bool(re.match(r"\s*\+\s*[A-Za-z_(]", after)) \
            or bool(re.match(r"\s*\)\s*\.\s*append\s*\(\s*[A-Za-z_]", after)) \
            or (re.search(r"%[sd]|\{\d+\}", lit) is not None
                and re.search(r"(format|formatted)\s*\(\s*$", before) is not None) \
            or (re.search(r"%[sd]", lit) is not None and re.match(r"\s*\.\s*formatted\s*\(", after) is not None)
        if dynamic:
            emit("JAVA-SQL-001", m.start())

    # -- path traversal -------------------------------------------------------------------------
    guarded = bool(_PATH_GUARD.search(code)) and ".startsWith(" in code.replace(" ", "")
    if not guarded:
        for m in _PATH_SINK.finditer(code):
            arg = _args(text, m.end() - 1)
            if arg.strip() and is_tainted(arg):
                emit("JAVA-PATH-001", m.start())

    # -- deserialisation ------------------------------------------------------------------------
    for m in re.finditer(r"\bnew\s+(?:[\w.]+\.)?(ObjectInputStream|XMLDecoder)\s*\(", code):
        emit("JAVA-DESER-001", m.start(), m.group(1))
    if "ObjectInputStream" not in code:
        for m in re.finditer(r"\.\s*readObject\s*\(\s*\)", code):
            emit("JAVA-DESER-001", m.start(), "readObject")

    # -- weak hash / cipher -----------------------------------------------------------------------
    for m in _WEAK_ALGO.finditer(text):
        emit("JAVA-HASH-001", m.start(), m.group(1))

    # -- weak random for secrets ------------------------------------------------------------------
    for m in re.finditer(r"\bnew\s+(?:java\.util\.)?Random\s*\(|\bMath\s*\.\s*random\s*\(|\bThreadLocalRandom\b", code):
        stmt = _statement_around(text, m.start())
        if any(is_sensitive_name(i) for i in _idents(stmt)):
            emit("JAVA-RAND-001", m.start())

    # -- hardcoded credentials --------------------------------------------------------------------
    for m in re.finditer(r"\b([A-Za-z_$][\w$]*)\s*(?<![=!<>])=(?!=)\s*(" + _STRING + r")\s*(?=[;,)])", text):
        if is_sensitive_name(m.group(1)) and not is_placeholder_secret(m.group(2)[1:-1]):
            emit("JAVA-CRED-001", m.start(), m.group(1))
    for m in re.finditer(r"\b([A-Za-z_$][\w$]*)\s*\.\s*(?:equals|equalsIgnoreCase|contentEquals)\s*\(\s*("
                         + _STRING + r")\s*\)", text):
        if is_sensitive_name(m.group(1)) and not is_placeholder_secret(m.group(2)[1:-1]):
            emit("JAVA-CRED-001", m.start(), m.group(1))
    for m in re.finditer(r"(" + _STRING + r")\s*\.\s*(?:equals|equalsIgnoreCase|contentEquals)\s*\(\s*"
                         r"([A-Za-z_$][\w$.]*)\s*\)", text):
        if is_sensitive_name(m.group(2)) and not is_placeholder_secret(m.group(1)[1:-1]):
            emit("JAVA-CRED-001", m.start(), m.group(2))
    for m in re.finditer(r"\bset([A-Z][\w$]*)\s*\(\s*(" + _STRING + r")\s*\)", text):
        if is_sensitive_name(m.group(1)) and not is_placeholder_secret(m.group(2)[1:-1]):
            emit("JAVA-CRED-001", m.start(), m.group(1))

    # -- XXE --------------------------------------------------------------------------------------
    if not _XML_HARDENED.search(text):
        for m in _XML_FACTORY.finditer(code):
            emit("JAVA-XXE-001", m.start())

    # -- temp files -------------------------------------------------------------------------------
    for m in re.finditer(r"\bFile\s*\.\s*createTempFile\s*\(", code):
        emit("JAVA-TMP-001", m.start())
    for m in re.finditer(r'"(?:/var)?/tmp/[^"\n]*"', text):
        emit("JAVA-TMP-001", m.start())

    # -- logging of sensitive names -----------------------------------------------------------------
    for m in _LOG_CALL.finditer(code):
        arg = _args(text, m.end() - 1)
        names = _idents(arg)
        names += [k.group(1) for k in re.finditer(r'(?:get\w*\s*\(|\[)\s*"([A-Za-z][\w-]*)"', arg)]
        hit = [n for n in names if is_sensitive_name(n)]
        if hit:
            emit("JAVA-LOG-001", m.start(), hit[0])

    # -- float money ----------------------------------------------------------------------------------
    for m in re.finditer(r"\b(?:double|float|Double|Float)\s+([A-Za-z_$][\w$]*)\s*(?=[=;,)])", code):
        if is_money_name(m.group(1)):
            emit("JAVA-FLOAT-001", m.start(), m.group(1))

    return sorted(out, key=lambda f: (f.line, f.rule_id))


def scan_file(path: str) -> list[SastFinding]:
    with open(path, "rb") as fh:
        data = fh.read()
    return scan_source(data.decode("utf-8", errors="replace"), path)
