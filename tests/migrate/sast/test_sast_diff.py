import json

import pytest

from toride.migrate.sast import (CARRIED, INTRODUCED, REMOVED, RAN, SKIPPED, FAILED, SastDiff, SastFinding,
                                 SastReport, ToolStatus, sast_diff)


def finding(cwe, sev="high", file="a", line=1, tool="t"):
    return SastFinding(tool=tool, rule_id="R", cwe=cwe, category="", severity=sev, file=file, line=line,
                       message="m")


def report(*findings, lang="python", files=("a",), tools=None):
    tools = tools if tools is not None else [ToolStatus("toride-" + lang, RAN)]
    return SastReport(language=lang, files=list(files), tools=tools, findings=list(findings))


def test_introduced_carried_removed_by_category():
    before = report(finding("CWE-78"), finding("CWE-798"), lang="cobol")
    after = report(finding("CWE-78"), finding("CWE-89"), finding("CWE-89", line=2))
    d = sast_diff(before, after)
    assert [(c.category, c.status, c.before_count, c.after_count) for c in d.categories] == [
        ("sql-injection", INTRODUCED, 0, 2),
        ("command-injection", CARRIED, 1, 1),
        ("hardcoded-credentials", REMOVED, 1, 0),
    ]
    assert [c.category for c in d.introduced] == ["sql-injection"]
    assert [c.category for c in d.carried_over] == ["command-injection"]
    assert [c.category for c in d.removed] == ["hardcoded-credentials"]
    assert d.introduced_count == 2 and not d.clean and d.exit_code == 1
    assert d.introduced[0].cwe == "CWE-89" and d.introduced[0].title


def test_related_cwe_ids_are_the_same_category():
    # COBOL side says CWE-73 (file name from input), bandit-style side says CWE-22: same weakness
    d = sast_diff(report(finding("CWE-73"), lang="cobol"), report(finding("CWE-22")))
    assert [c.status for c in d.categories] == [CARRIED] and d.clean
    d = sast_diff(report(finding("CWE-798"), lang="cobol"), report(finding("CWE-259")))
    assert [c.status for c in d.categories] == [CARRIED]


def test_clean_verdict_does_not_overclaim():
    d = sast_diff(report(lang="cobol"), report(tools=[ToolStatus("bandit", RAN), ToolStatus("toride-python", RAN)]))
    assert d.clean and d.exit_code == 0 and d.introduced_count == 0
    assert d.verdict.startswith("新しく持ち込まれた検出: 0 件（検査ツールの既知パターンの範囲で")
    assert "証明ではありません" in d.verdict
    assert "bandit" in d.verdict and "toride-python" in d.verdict      # says what actually ran
    for word in ("安全", "脆弱性なし", "脆弱性はありません", "脆弱性 0"):
        assert word not in d.verdict


def test_introduced_verdict_names_the_categories():
    d = sast_diff(report(lang="cobol"), report(finding("CWE-78"), finding("CWE-502", sev="medium")))
    assert d.verdict.startswith("新しく持ち込まれた検出: 2 件（2 分類")
    assert "CWE-78" in d.verdict and "CWE-502" in d.verdict and "既知パターンの範囲で" in d.verdict


def test_carried_over_is_reported_in_the_verdict_but_is_not_introduced():
    d = sast_diff(report(finding("CWE-78"), lang="cobol"), report(finding("CWE-78")))
    assert d.clean and d.introduced == []
    assert "新しく持ち込まれた検出: 0 件" in d.verdict and "元から引き継いだ検出: 1 件（1 分類）" in d.verdict


def test_informational_findings_are_listed_but_do_not_decide():
    before = report(finding("CWE-190", sev="info"), lang="cobol")
    after = report(finding("CWE-1339", sev="info"), finding("CWE-190", sev="info"))
    d = sast_diff(before, after)
    assert d.categories == [] and d.clean and d.exit_code == 0
    assert [(c.category, c.status) for c in d.informational] == [
        ("imprecise-arithmetic", INTRODUCED), ("integer-overflow", CARRIED)]
    assert any("参考" in ln for ln in d.summary_lines())


def test_threshold_is_configurable():
    before = report(lang="cobol")
    after = report(finding("CWE-1339", sev="info"), finding("CWE-377", sev="low"), finding("CWE-78", sev="high"))
    assert sast_diff(before, after, min_severity="info").introduced_count == 3
    assert sast_diff(before, after).introduced_count == 2                      # default: low and above
    assert sast_diff(before, after, min_severity="medium").introduced_count == 1
    high = sast_diff(before, after, min_severity="high")
    assert high.introduced_count == 1 and len(high.informational) == 2
    with pytest.raises(ValueError):
        sast_diff(before, after, min_severity="critical")


def test_info_before_and_real_after_counts_as_introduced():
    # an informational note in the original must not excuse a real finding after the migration
    d = sast_diff(report(finding("CWE-78", sev="info"), lang="cobol"), report(finding("CWE-78", sev="high")))
    assert [c.status for c in d.categories] == [INTRODUCED] and d.exit_code == 1


def test_more_instances_in_a_carried_category():
    before = report(finding("CWE-78"), lang="cobol")
    after = report(finding("CWE-78"), finding("CWE-78", line=2), finding("CWE-78", line=3))
    d = sast_diff(before, after)
    assert [c.increased for c in d.categories] == [2] and [c.category for c in d.increased] == ["command-injection"]
    assert d.clean                                            # default: flagged for review only
    assert "同じ分類で件数が増えたもの: +2 件（要確認）" in d.verdict
    strict = sast_diff(before, after, strict_counts=True)
    assert strict.introduced_count == 2 and strict.exit_code == 1
    assert "新しく持ち込まれた検出: 2 件" in strict.verdict and "+2 件" in strict.verdict


def test_tools_that_did_not_run_are_named_in_the_verdict():
    tools = [ToolStatus("bandit", SKIPPED, "bandit が未導入"), ToolStatus("semgrep", FAILED, "300 秒で時間切れ"),
             ToolStatus("toride-python", RAN)]
    d = sast_diff(report(lang="cobol"), report(tools=tools))
    assert d.exit_code == 0
    assert "注意: 動かなかった検査があります" in d.verdict
    assert "未導入" in d.verdict and "時間切れ" in d.verdict
    assert "実行した検査: toride-python" in d.verdict
    assert any("bandit" in p for p in d.problems) and any("semgrep" in p for p in d.problems)


@pytest.mark.parametrize("before_files,after_files,side", [((), ("a",), "移行前"), (("a",), (), "移行後")])
def test_nothing_to_compare_is_undecidable_not_clean(before_files, after_files, side):
    d = sast_diff(report(lang="cobol", files=before_files), report(files=after_files))
    assert not d.decidable and not d.clean and d.exit_code == 2
    assert d.verdict.startswith("判定できません") and side in d.verdict
    assert "0 件" not in d.verdict.split("判定できません")[0]


def test_diff_json_round_trip_and_summary():
    before = report(finding("CWE-78"), finding("CWE-190", sev="info"), lang="cobol")
    after = report(finding("CWE-78", tool="bandit"), finding("CWE-89", sev="medium"),
                   tools=[ToolStatus("bandit", RAN, version="bandit 1.9.4"), ToolStatus("semgrep", SKIPPED, "未導入")])
    d = sast_diff(before, after)
    data = json.loads(d.to_json())
    assert data["introduced_categories"] == ["sql-injection"] and data["carried_over_categories"] == ["command-injection"]
    assert data["exit_code"] == 1 and data["introduced_count"] == 1 and data["verdict"] == d.verdict
    again = SastDiff.from_dict(data)
    assert again.to_dict() == data
    text = "\n".join(d.summary_lines())
    assert "[持ち込み] CWE-89" in text and "[引き継ぎ] CWE-78" in text and "未導入" in text


def test_to_plugin_result_uses_the_shared_schema():
    d = sast_diff(report(finding("CWE-78"), lang="cobol"), report(finding("CWE-78"), finding("CWE-89", sev="medium")))
    res = d.to_plugin_result(target="demo")
    assert res.plugin == "migrate-sast" and res.ok is False and res.summary == d.verdict
    assert res.metrics["introduced"] == 1 and res.metrics["carried_over_categories"] == 1
    assert sorted(f.severity for f in res.findings) == ["high", "medium"]
    assert any("持ち込み" in f.title for f in res.findings) and any("引き継ぎ" in f.title for f in res.findings)
    json.dumps(res.to_dict())
