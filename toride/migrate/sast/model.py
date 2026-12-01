"""Data model for the SAST diff (metric 3: 脆弱性を持ち込まない).

Stdlib only. Everything is plain JSON so a report can be archived and re-read offline.

Findings from every engine (bandit, semgrep, toride's own COBOL / Python / Java checks) are
normalised to a *category* (a slug such as ``command-injection``) with one canonical CWE id.
The diff compares categories, because line numbers and rule ids do not survive a migration
from COBOL to another language.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

SEVERITIES = ("info", "low", "medium", "high")

RAN = "ran"
SKIPPED = "skipped"
FAILED = "failed"
STATUSES = (RAN, SKIPPED, FAILED)

# slug -> (canonical CWE, other CWE ids folded into the same category, Japanese title)
CATEGORIES: dict[str, tuple[str, tuple[str, ...], str]] = {
    "command-injection": ("CWE-78", ("CWE-77", "CWE-88"), "OS コマンドの組み立て・実行"),
    "code-injection": ("CWE-95", ("CWE-94",), "文字列をコードとして実行（eval など）"),
    "sql-injection": ("CWE-89", (), "SQL 文の文字列組み立て"),
    "path-traversal": ("CWE-22", ("CWE-23", "CWE-36", "CWE-73"), "入力から作ったファイル名・パス"),
    "insecure-deserialization": ("CWE-502", (), "信頼できないデータの復元（pickle など）"),
    "weak-crypto": ("CWE-327", ("CWE-326", "CWE-328", "CWE-916"), "弱いハッシュ・暗号"),
    "weak-random": ("CWE-330", ("CWE-338",), "安全でない乱数"),
    "hardcoded-credentials": ("CWE-798", ("CWE-259", "CWE-321"), "ソースに書かれたパスワード・鍵"),
    "xxe": ("CWE-611", ("CWE-776",), "外部実体を許す XML パーサ"),
    "insecure-temp-file": ("CWE-377", ("CWE-378", "CWE-379"), "安全でない一時ファイル"),
    "sensitive-logging": ("CWE-532", (), "秘密らしい項目の表示・ログ出力"),
    "integer-overflow": ("CWE-190", (), "桁あふれを確かめない計算"),
    "unchecked-index": ("CWE-129", (), "範囲を確かめない添字"),
    "imprecise-arithmetic": ("CWE-1339", ("CWE-681",), "金額らしい値の浮動小数点計算"),
}

_CWE_TO_SLUG: dict[str, str] = {}
for _slug, (_canon, _aliases, _title) in CATEGORIES.items():
    _CWE_TO_SLUG[_canon] = _slug
    for _a in _aliases:
        _CWE_TO_SLUG[_a] = _slug

_CWE_RE = re.compile(r"(?i)cwe[-_ :]*(\d+)")


def normalize_cwe(value: Any) -> str:
    """'cwe-78', 78, 'CWE-78: OS Command Injection', ['CWE-78', ...] -> 'CWE-78'; unknown -> ''."""
    if isinstance(value, (list, tuple)):
        for v in value:
            got = normalize_cwe(v)
            if got:
                return got
        return ""
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, int):
        return f"CWE-{value}" if value > 0 else ""
    text = str(value).strip()
    m = _CWE_RE.search(text)
    if m:
        return f"CWE-{int(m.group(1))}"
    if text.isdigit() and int(text) > 0:
        return f"CWE-{int(text)}"
    return ""


def category_for(cwe: str) -> str:
    """Category slug for a CWE id. Unknown CWE ids keep their own bucket ('cwe-703')."""
    cwe = normalize_cwe(cwe)
    if not cwe:
        return "uncategorized"
    return _CWE_TO_SLUG.get(cwe, cwe.lower())


def canonical_cwe(category: str) -> str:
    if category in CATEGORIES:
        return CATEGORIES[category][0]
    m = re.fullmatch(r"cwe-(\d+)", category)
    return f"CWE-{m.group(1)}" if m else ""


def category_title(category: str) -> str:
    return CATEGORIES[category][2] if category in CATEGORIES else category


def severity_rank(severity: str) -> int:
    return SEVERITIES.index(severity)


_STR_LIT = re.compile(r"\"(?:[^\"\\\n]|\\.|\"\")*(?:\"|$)|'(?:[^'\\\n]|\\.|'')*(?:'|$)", re.M)


def redact_literals(text: str) -> str:
    """Mask string literals. Used for credential findings so reports never repeat a secret."""
    return _STR_LIT.sub(lambda m: m.group(0)[0] + "***" + m.group(0)[0], text)


@dataclass
class SastFinding:
    tool: str            # engine that produced it: bandit | semgrep | toride-cobol | toride-python | toride-java
    rule_id: str
    cwe: str             # e.g. "CWE-78" ('' when the engine gave none)
    category: str        # slug, see CATEGORIES
    severity: str        # one of SEVERITIES
    file: str
    line: int
    message: str
    snippet: str = ""
    also_reported_by: list[str] = field(default_factory=list)   # "tool:rule_id" of merged duplicates
    end_line: int = 0    # last line of the flagged expression (0 = same as ``line``)

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"bad severity: {self.severity!r}")
        self.cwe = normalize_cwe(self.cwe)
        if not self.category:
            self.category = category_for(self.cwe)
        self.line = int(self.line)
        self.end_line = max(int(self.end_line or 0), self.line)
        if self.category == "hardcoded-credentials":
            self.snippet = redact_literals(self.snippet)
        self.snippet = self.snippet.strip()[:200]

    @property
    def engines(self) -> list[str]:
        return sorted({self.tool, *(e.split(":", 1)[0] for e in self.also_reported_by)})

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "SastFinding":
        return SastFinding(**d)


@dataclass
class ToolStatus:
    tool: str
    status: str                  # ran | skipped | failed
    reason: str = ""             # why skipped / failed
    version: str = ""
    command: list[str] = field(default_factory=list)   # argv actually used (audit trail)
    warnings: list[str] = field(default_factory=list)  # e.g. files the tool could not parse
    findings: int = 0            # raw findings before de-duplication
    language: str = ""           # which language's scan this status belongs to

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"bad status: {self.status!r}")
        if self.status != RAN and not self.reason:
            raise ValueError("skipped / failed status needs a reason")

    def describe(self) -> str:
        label = {RAN: "実行", SKIPPED: "スキップ", FAILED: "失敗"}[self.status]
        text = f"{self.tool}[{self.language}]: {label}" if self.language else f"{self.tool}: {label}"
        if self.version:
            text += f" ({self.version})"
        if self.reason:
            text += f" — {self.reason}"
        return text


@dataclass
class SastReport:
    language: str                                        # cobol | python | java | mixed
    targets: list[str] = field(default_factory=list)     # what the caller asked to scan
    files: list[str] = field(default_factory=list)       # files actually examined
    tools: list[ToolStatus] = field(default_factory=list)
    findings: list[SastFinding] = field(default_factory=list)
    created: str = field(default_factory=lambda: _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"))

    # -- queries -------------------------------------------------------------
    def tool(self, name: str) -> ToolStatus | None:
        for t in self.tools:
            if t.tool == name:
                return t
        return None

    def by_category(self, min_severity: str = "info") -> dict[str, list[SastFinding]]:
        floor = severity_rank(min_severity)
        out: dict[str, list[SastFinding]] = {}
        for f in self.findings:
            if severity_rank(f.severity) >= floor:
                out.setdefault(f.category, []).append(f)
        return out

    def problems(self) -> list[str]:
        """Reasons this scan is less complete than a full one (never hidden from the verdict)."""
        out = []
        if not self.files:
            out.append("検査できるファイルが 0 件")
        for t in self.tools:
            if t.status != RAN:
                out.append(t.describe())
            for w in t.warnings:
                out.append(f"{t.tool}: {w}")
        return out

    # -- JSON ----------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    def to_json(self, **kw: Any) -> str:
        kw.setdefault("ensure_ascii", False)
        kw.setdefault("indent", 2)
        return json.dumps(self.to_dict(), **kw)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "SastReport":
        d = dict(d)
        d["tools"] = [ToolStatus(**t) for t in d.get("tools", [])]
        d["findings"] = [SastFinding.from_dict(f) for f in d.get("findings", [])]
        return SastReport(**d)

    @staticmethod
    def from_json(text: str) -> "SastReport":
        return SastReport.from_dict(json.loads(text))

    @staticmethod
    def merge(reports: Iterable["SastReport"]) -> "SastReport":
        reports = list(reports)
        langs = sorted({r.language for r in reports})
        out = SastReport(language=langs[0] if len(langs) == 1 else "mixed")
        for r in reports:
            out.targets += [t for t in r.targets if t not in out.targets]
            out.files += [f for f in r.files if f not in out.files]
            out.tools += r.tools
            out.findings += r.findings
        out.findings = dedupe(out.findings)
        return out


_MAX_SPAN = 15      # a finding's line range is capped so one huge match cannot swallow others


def dedupe(findings: Iterable[SastFinding]) -> list[SastFinding]:
    """Merge findings that point at the same place and category, i.e. the same weakness seen by
    several engines. "Same place" = same file and same line, or overlapping line ranges (engines
    disagree on which line of a multi-line call to report). The most severe finding is kept; the
    others are listed in ``also_reported_by``."""
    groups: dict[tuple[str, str], list[SastFinding]] = {}
    for f in findings:
        groups.setdefault((f.file, f.category), []).append(f)
    out: list[SastFinding] = []
    for group in groups.values():
        group.sort(key=lambda f: (f.line, f.end_line))
        cur: SastFinding | None = None
        cur_end = 0
        for f in group:
            f_end = min(f.end_line, f.line + _MAX_SPAN)
            if cur is None or f.line > cur_end:
                if cur is not None:
                    out.append(cur)
                cur = dataclasses.replace(f, also_reported_by=list(f.also_reported_by))
                cur_end = f_end
                continue
            keep, drop = (f, cur) if severity_rank(f.severity) > severity_rank(cur.severity) else (cur, f)
            others = set(keep.also_reported_by) | set(drop.also_reported_by) | {f"{drop.tool}:{drop.rule_id}"}
            others.discard(f"{keep.tool}:{keep.rule_id}")
            cur = dataclasses.replace(keep, also_reported_by=sorted(others),
                                      line=min(keep.line, drop.line), end_line=max(cur_end, f_end))
            cur_end = max(cur_end, f_end)
        if cur is not None:
            out.append(cur)
    return sorted(out, key=lambda f: (f.file, f.line, f.category, f.rule_id))


@dataclass(frozen=True)
class Rule:
    """A built-in (non-semgrep) check. ``rationale`` is the one-line reason shown to the user."""
    id: str
    cwe: str
    severity: str
    rationale: str

    @property
    def category(self) -> str:
        return category_for(self.cwe)

    def finding(self, tool: str, file: str, line: int, snippet: str = "", detail: str = "",
                severity: str | None = None, end_line: int = 0) -> SastFinding:
        message = self.rationale if not detail else f"{self.rationale} [{detail}]"
        return SastFinding(tool=tool, rule_id=self.id, cwe=self.cwe, category=self.category,
                           severity=severity or self.severity, file=file, line=line,
                           message=message, snippet=snippet, end_line=end_line)
