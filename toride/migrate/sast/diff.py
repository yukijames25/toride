"""SAST diff: which weakness categories are NEW after the migration (metric 3).

Line numbers and rule ids cannot be matched between a COBOL program and its Python / Java
migration, so findings are compared by *category* (normalised CWE, see model.CATEGORIES):

* introduced   — category found after, not before
* carried over — category found on both sides. A faithful migration of a vulnerable original
                 lands here: not "introduced", but still reported.
* removed      — category found before, not after

Within a carried-over category the instance counts are compared too; "more after than before"
is flagged (``increased``) and, with ``strict_counts=True``, also fails the verdict.

The verdict never claims absence of vulnerabilities — only that the known patterns of the tools
that actually ran found nothing new.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from typing import Any

from .model import (RAN, SEVERITIES, SastFinding, SastReport, ToolStatus, canonical_cwe,
                    category_title, severity_rank)

INTRODUCED = "introduced"
CARRIED = "carried_over"
REMOVED = "removed"

DEFAULT_MIN_SEVERITY = "low"     # info findings are listed but do not decide the verdict
CAVEAT = "検査ツールの既知パターンの範囲で"


@dataclass
class CategoryDiff:
    category: str
    cwe: str
    title: str
    status: str                                   # introduced | carried_over | removed
    before: list[SastFinding] = field(default_factory=list)
    after: list[SastFinding] = field(default_factory=list)

    @property
    def before_count(self) -> int:
        return len(self.before)

    @property
    def after_count(self) -> int:
        return len(self.after)

    @property
    def increased(self) -> int:
        """Extra instances after the migration inside a carried-over category."""
        return max(0, self.after_count - self.before_count) if self.status == CARRIED else 0

    @staticmethod
    def _max(findings: list[SastFinding]) -> str:
        return max((f.severity for f in findings), key=severity_rank, default="")

    @property
    def max_severity_before(self) -> str:
        return self._max(self.before)

    @property
    def max_severity_after(self) -> str:
        return self._max(self.after)

    def to_dict(self) -> dict[str, Any]:
        d = dataclasses.asdict(self)
        d.update(before_count=self.before_count, after_count=self.after_count, increased=self.increased,
                 max_severity_before=self.max_severity_before, max_severity_after=self.max_severity_after)
        return d

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "CategoryDiff":
        return CategoryDiff(category=d["category"], cwe=d["cwe"], title=d["title"], status=d["status"],
                            before=[SastFinding.from_dict(f) for f in d.get("before", [])],
                            after=[SastFinding.from_dict(f) for f in d.get("after", [])])


def _group(before: dict[str, list[SastFinding]], after: dict[str, list[SastFinding]]) -> list[CategoryDiff]:
    out = []
    for cat in sorted(set(before) | set(after)):
        b, a = before.get(cat, []), after.get(cat, [])
        status = CARRIED if (a and b) else (INTRODUCED if a else REMOVED)
        cwe = canonical_cwe(cat) or next((f.cwe for f in a + b if f.cwe), "")
        out.append(CategoryDiff(category=cat, cwe=cwe, title=category_title(cat), status=status,
                                before=list(b), after=list(a)))
    order = {INTRODUCED: 0, CARRIED: 1, REMOVED: 2}
    return sorted(out, key=lambda c: (order[c.status], c.category))


@dataclass
class SastDiff:
    min_severity: str
    strict_counts: bool
    categories: list[CategoryDiff]                 # findings at or above ``min_severity``
    informational: list[CategoryDiff]              # findings below it: listed, never judged
    before_tools: list[ToolStatus] = field(default_factory=list)
    after_tools: list[ToolStatus] = field(default_factory=list)
    before_files: int = 0
    after_files: int = 0
    problems: list[str] = field(default_factory=list)   # anything that narrows what was checked
    verdict: str = ""

    # -- views ---------------------------------------------------------------------------------
    @property
    def introduced(self) -> list[CategoryDiff]:
        return [c for c in self.categories if c.status == INTRODUCED]

    @property
    def carried_over(self) -> list[CategoryDiff]:
        return [c for c in self.categories if c.status == CARRIED]

    @property
    def removed(self) -> list[CategoryDiff]:
        return [c for c in self.categories if c.status == REMOVED]

    @property
    def increased(self) -> list[CategoryDiff]:
        return [c for c in self.categories if c.increased]

    @property
    def introduced_count(self) -> int:
        """Instances in new categories (+ extra instances in old ones when strict_counts)."""
        n = sum(c.after_count for c in self.introduced)
        if self.strict_counts:
            n += sum(c.increased for c in self.increased)
        return n

    @property
    def decidable(self) -> bool:
        """False when one side had no scannable file: there is nothing to compare."""
        return self.before_files > 0 and self.after_files > 0

    @property
    def clean(self) -> bool:
        return self.decidable and self.introduced_count == 0

    @property
    def exit_code(self) -> int:
        if not self.decidable:
            return 2
        return 0 if self.introduced_count == 0 else 1

    # -- text ----------------------------------------------------------------------------------
    def _make_verdict(self) -> str:
        if not self.decidable:
            side = "移行前" if self.before_files == 0 else "移行後"
            return f"判定できません: {side}に検査できるファイルがありません"
        after_ran = list(dict.fromkeys(t.tool for t in self.after_tools if t.status == RAN))
        scope = f"{CAVEAT}。実行した検査: {', '.join(after_ran) or 'なし'}"
        n = self.introduced_count
        if n == 0:
            text = f"新しく持ち込まれた検出: 0 件（{scope}。脆弱性がないことの証明ではありません）"
        else:
            cats = [f"{c.cwe or c.category} {c.title}" for c in self.introduced]
            if self.strict_counts:
                cats += [f"{c.cwe or c.category} {c.title}（+{c.increased} 件）" for c in self.increased]
            text = f"新しく持ち込まれた検出: {n} 件（{len(cats)} 分類: {' / '.join(cats)}。{scope}）"
        carried = sum(c.after_count for c in self.carried_over)
        if carried:
            text += f"。元から引き継いだ検出: {carried} 件（{len(self.carried_over)} 分類）"
        if self.increased and not self.strict_counts:
            extra = sum(c.increased for c in self.increased)
            text += f"。同じ分類で件数が増えたもの: +{extra} 件（要確認）"
        missing = [t for t in self.after_tools if t.status != RAN]
        if missing:
            text += "。注意: 動かなかった検査があります（" + "; ".join(t.describe() for t in missing) + "）"
        return text

    def summary_lines(self) -> list[str]:
        lines = [self.verdict, ""]
        lines.append(f"移行前: {self.before_files} ファイル / 移行後: {self.after_files} ファイル"
                     f"（判定に使う重大度: {self.min_severity} 以上）")
        for label, tools in (("移行前の検査", self.before_tools), ("移行後の検査", self.after_tools)):
            lines.append(f"{label}: " + ("; ".join(t.describe() for t in tools) or "なし"))
        names = {INTRODUCED: "持ち込み", CARRIED: "引き継ぎ", REMOVED: "解消"}
        for c in self.categories:
            mark = f"  ※ +{c.increased} 件増" if c.increased else ""
            lines.append(f"[{names[c.status]}] {c.cwe or '-'} {c.category} — {c.title}: "
                         f"前 {c.before_count} 件 → 後 {c.after_count} 件{mark}")
            shown = c.after if c.status != REMOVED else c.before
            for f in shown:
                lines.append(f"    {f.severity:<6} {f.file}:{f.line}  {f.message}  ({', '.join(f.engines)})")
        if self.informational:
            lines.append(f"参考（{self.min_severity} 未満。判定には使わない）:")
            for c in self.informational:
                lines.append(f"    [{names[c.status]}] {c.cwe or '-'} {c.category}: "
                             f"前 {c.before_count} 件 → 後 {c.after_count} 件")
        for p in self.problems:
            lines.append(f"注意: {p}")
        return lines

    # -- JSON ----------------------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "exit_code": self.exit_code,
            "min_severity": self.min_severity,
            "strict_counts": self.strict_counts,
            "introduced_count": self.introduced_count,
            "introduced_categories": [c.category for c in self.introduced],
            "carried_over_categories": [c.category for c in self.carried_over],
            "removed_categories": [c.category for c in self.removed],
            "increased_categories": [c.category for c in self.increased],
            "before_files": self.before_files,
            "after_files": self.after_files,
            "problems": list(self.problems),
            "before_tools": [dataclasses.asdict(t) for t in self.before_tools],
            "after_tools": [dataclasses.asdict(t) for t in self.after_tools],
            "categories": [c.to_dict() for c in self.categories],
            "informational": [c.to_dict() for c in self.informational],
        }

    def to_json(self, **kw: Any) -> str:
        kw.setdefault("ensure_ascii", False)
        kw.setdefault("indent", 2)
        return json.dumps(self.to_dict(), **kw)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "SastDiff":
        return SastDiff(
            min_severity=d["min_severity"], strict_counts=d["strict_counts"],
            categories=[CategoryDiff.from_dict(c) for c in d.get("categories", [])],
            informational=[CategoryDiff.from_dict(c) for c in d.get("informational", [])],
            before_tools=[ToolStatus(**t) for t in d.get("before_tools", [])],
            after_tools=[ToolStatus(**t) for t in d.get("after_tools", [])],
            before_files=d.get("before_files", 0), after_files=d.get("after_files", 0),
            problems=list(d.get("problems", [])), verdict=d.get("verdict", ""))

    def to_plugin_result(self, target: str = ""):
        """Render as toride.core.result.PluginResult for the lab report."""
        from toride.core.result import Finding, PluginResult, Table
        findings = []
        for c in self.categories:
            if c.status == REMOVED:
                continue
            label = "移行で持ち込み" if c.status == INTRODUCED else "元から引き継ぎ"
            for f in c.after:
                findings.append(Finding(
                    id=f"SAST-{c.status.upper()}-{f.rule_id}", severity=f.severity,
                    title=f"[{label}] {c.cwe} {c.title}", detail=f"{f.message}\n{f.snippet}".strip(),
                    location=f"{f.file}:{f.line}"))
        names = {INTRODUCED: "持ち込み", CARRIED: "引き継ぎ", REMOVED: "解消"}
        table = Table(
            title="SAST 差分（分類ごと）", columns=["状態", "CWE", "分類", "前", "後"],
            rows=[[names[c.status], c.cwe, c.title, c.before_count, c.after_count]
                  for c in self.categories + self.informational],
            note=f"{self.min_severity} 未満の検出は参考として並べ、判定には使わない。" + "; ".join(self.problems))
        return PluginResult(
            plugin="migrate-sast", title="移行前後の SAST 差分", target=target, ok=self.clean,
            summary=self.verdict,
            metrics={"introduced": self.introduced_count,
                     "introduced_categories": len(self.introduced),
                     "carried_over_categories": len(self.carried_over),
                     "removed_categories": len(self.removed),
                     "increased_instances": sum(c.increased for c in self.increased)},
            findings=findings, tables=[table])


def sast_diff(before: SastReport, after: SastReport, *, min_severity: str = DEFAULT_MIN_SEVERITY,
              strict_counts: bool = False) -> SastDiff:
    """Compare two reports by weakness category.

    ``min_severity``: findings below it (by default: ``info``) are listed under
    ``informational`` and excluded from the verdict.
    ``strict_counts``: also treat "same category, more instances than before" as introduced.
    """
    if min_severity not in SEVERITIES:
        raise ValueError(f"bad min_severity: {min_severity!r}")
    floor = severity_rank(min_severity)

    def split(report: SastReport) -> tuple[dict[str, list[SastFinding]], dict[str, list[SastFinding]]]:
        judged: dict[str, list[SastFinding]] = {}
        info: dict[str, list[SastFinding]] = {}
        for f in report.findings:
            (judged if severity_rank(f.severity) >= floor else info).setdefault(f.category, []).append(f)
        return judged, info

    b_judged, b_info = split(before)
    a_judged, a_info = split(after)
    problems = [f"移行前: {p}" for p in before.problems()] + [f"移行後: {p}" for p in after.problems()]
    diff = SastDiff(min_severity=min_severity, strict_counts=strict_counts,
                    categories=_group(b_judged, a_judged), informational=_group(b_info, a_info),
                    before_tools=list(before.tools), after_tools=list(after.tools),
                    before_files=len(before.files), after_files=len(after.files), problems=problems)
    diff.verdict = diff._make_verdict()
    return diff
