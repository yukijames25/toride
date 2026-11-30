import json

import pytest

from toride.migrate.sast.model import (CATEGORIES, FAILED, RAN, SKIPPED, SastFinding, SastReport,
                                       ToolStatus, canonical_cwe, category_for, dedupe,
                                       normalize_cwe, redact_literals)


def f(tool="toride-python", rule="R1", cwe="CWE-78", sev="high", file="/x/a.py", line=3, **kw):
    return SastFinding(tool=tool, rule_id=rule, cwe=cwe, category="", severity=sev, file=file,
                       line=line, message="m", **kw)


@pytest.mark.parametrize("raw,want", [
    ("CWE-78", "CWE-78"), ("cwe-78", "CWE-78"), (78, "CWE-78"), ("78", "CWE-78"),
    ("CWE-089: SQL Injection", "CWE-89"), (["CWE-22: Path Traversal", "CWE-73"], "CWE-22"),
    ("", ""), (None, ""), ("nonsense", ""), (0, ""),
])
def test_normalize_cwe(raw, want):
    assert normalize_cwe(raw) == want


def test_categories_fold_related_cwe_ids():
    assert category_for("CWE-78") == "command-injection"
    assert category_for("CWE-73") == category_for("CWE-22") == "path-traversal"
    assert category_for("CWE-259") == category_for("CWE-798") == "hardcoded-credentials"
    assert category_for("CWE-94") == category_for("CWE-95") == "code-injection"
    assert category_for("CWE-703") == "cwe-703"          # unknown ids keep their own bucket
    assert category_for("") == "uncategorized"
    assert canonical_cwe("path-traversal") == "CWE-22"
    assert canonical_cwe("cwe-703") == "CWE-703"
    for slug, (canon, aliases, title) in CATEGORIES.items():
        assert category_for(canon) == slug and title
        assert all(category_for(a) == slug for a in aliases)


def test_finding_validates_and_normalises():
    x = f(cwe="cwe-73")
    assert x.cwe == "CWE-73" and x.category == "path-traversal" and x.end_line == x.line
    with pytest.raises(ValueError):
        f(sev="critical")


def test_credential_snippets_never_repeat_the_literal():
    x = f(cwe="CWE-798", snippet='password = "EXAMPLE-NOT-A-SECRET"')
    assert "EXAMPLE" not in x.snippet and x.snippet == 'password = "***"'
    # unterminated literal (COBOL continuation line) is masked to the end of the line
    assert "EXAMPLE" not in redact_literals('01 P PIC X(20) VALUE "EXAMPLE-NOT-A-SEC')
    # other categories keep their snippet
    assert f(cwe="CWE-78", snippet='os.system("ls " + x)').snippet == 'os.system("ls " + x)'


def test_tool_status_requires_reason_when_not_run():
    ToolStatus("bandit", RAN)
    with pytest.raises(ValueError):
        ToolStatus("bandit", SKIPPED)
    with pytest.raises(ValueError):
        ToolStatus("bandit", FAILED)
    with pytest.raises(ValueError):
        ToolStatus("bandit", "passed")


def test_dedupe_same_file_line_category_across_engines():
    merged = dedupe([
        f(tool="toride-python", rule="PY-CMD-001", sev="high"),
        f(tool="bandit", rule="B605", sev="high"),
        f(tool="semgrep", rule="toride-py-command-injection", sev="medium"),
        f(tool="bandit", rule="B301", cwe="CWE-502", sev="medium"),        # other category, same line
        f(tool="bandit", rule="B605", sev="high", line=9),                  # other line
        f(tool="bandit", rule="B605", sev="high", file="/x/b.py"),          # other file
    ])
    assert len(merged) == 4
    first = next(m for m in merged if m.file == "/x/a.py" and m.line == 3 and m.category == "command-injection")
    assert first.engines == ["bandit", "semgrep", "toride-python"]
    assert len(first.also_reported_by) == 2


def test_dedupe_keeps_most_severe_and_merges_overlapping_ranges():
    merged = dedupe([
        f(tool="semgrep", rule="s", sev="medium", line=10, end_line=12),
        f(tool="bandit", rule="B608", sev="high", line=11),
        f(tool="bandit", rule="B608", sev="high", line=13),
    ])
    assert [(m.line, m.severity, m.tool) for m in merged] == [(10, "high", "bandit"), (13, "high", "bandit")]
    assert merged[0].also_reported_by == ["semgrep:s"]


def test_dedupe_does_not_let_one_huge_match_swallow_distant_findings():
    merged = dedupe([f(tool="semgrep", rule="s", line=1, end_line=500), f(tool="bandit", rule="b", line=200)])
    assert len(merged) == 2


def test_report_json_round_trip():
    report = SastReport(
        language="python", targets=["migrated/"], files=["/x/a.py"],
        tools=[ToolStatus("bandit", RAN, "", "bandit 1.9.4", ["bandit", "--format", "json"], ["w"], 2, "python"),
               ToolStatus("semgrep", SKIPPED, "未導入", language="python"),
               ToolStatus("toride-python", FAILED, "boom")],
        findings=[f(snippet="os.system(x)", also_reported_by=["bandit:B605"], end_line=4),
                  f(cwe="CWE-1339", sev="info", line=8)])
    text = report.to_json()
    again = SastReport.from_json(text)
    assert again == report
    assert again.to_dict() == json.loads(text)
    assert "未導入" in text                                   # not escaped: readable Japanese
    assert again.tool("semgrep").status == SKIPPED and again.tool("nope") is None


def test_report_problems_lists_everything_that_narrowed_the_scan():
    report = SastReport(language="python", files=[], tools=[
        ToolStatus("bandit", RAN, warnings=["a.py: syntax error"]),
        ToolStatus("semgrep", SKIPPED, "未導入")])
    text = " | ".join(report.problems())
    assert "0 件" in text and "syntax error" in text and "semgrep" in text and "未導入" in text
    assert SastReport(language="cobol", files=["a.cob"], tools=[ToolStatus("toride-cobol", RAN)]).problems() == []


def test_merge_reports():
    a = SastReport(language="python", targets=["d"], files=["/x/a.py"], tools=[ToolStatus("bandit", RAN)],
                   findings=[f()])
    b = SastReport(language="java", targets=["d"], files=["/x/A.java"], tools=[ToolStatus("semgrep", RAN)],
                   findings=[f(file="/x/A.java", tool="toride-java")])
    m = SastReport.merge([a, b])
    assert m.language == "mixed" and m.targets == ["d"] and len(m.files) == 2
    assert [t.tool for t in m.tools] == ["bandit", "semgrep"] and len(m.findings) == 2
    assert set(m.by_category()) == {"command-injection"}
    assert len(m.by_category("high")["command-injection"]) == 2
    assert SastReport.merge([a]).language == "python"
    low = SastReport(language="python", findings=[f(sev="low")])
    assert low.by_category("medium") == {} and set(low.by_category("low")) == {"command-injection"}
