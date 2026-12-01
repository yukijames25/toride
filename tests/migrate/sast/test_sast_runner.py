"""Runner: fixture triples through the real pipeline, tool-missing fallback, offline semgrep argv."""
import json
import os

import pytest

from toride.migrate.sast import (FAILED, RAN, SKIPPED, find_tool, sast_diff, scan_cobol, scan_java,
                                 scan_paths, scan_python, semgrep_argv)
from toride.migrate.sast import runner

HAVE_BANDIT = find_tool("bandit") is not None
HAVE_SEMGREP = find_tool("semgrep") is not None
PY_BAD = {"command-injection", "path-traversal", "insecure-deserialization", "code-injection", "sql-injection"}
VULN = {"command-injection", "path-traversal", "hardcoded-credentials", "sensitive-logging"}


def cats(diff_list):
    return {c.category for c in diff_list}


# -- fixture triples (with whatever tools are installed) -----------------------------------------
def test_clean_python_migration_introduces_nothing(fx):
    before, after = scan_cobol(fx("clean", "orig")), scan_python(fx("clean", "py_clean"))
    assert len(before.files) == 1 and len(after.files) == 1
    d = sast_diff(before, after)
    assert d.introduced == [] and d.carried_over == [] and d.exit_code == 0
    assert "新しく持ち込まれた検出: 0 件" in d.verdict
    assert sast_diff(before, after, min_severity="info").introduced == []       # not even a note


def test_bad_python_migration_is_detected(fx):
    d = sast_diff(scan_cobol(fx("clean", "orig")), scan_python(fx("clean", "py_bad")))
    assert cats(d.introduced) == PY_BAD
    assert d.exit_code == 1 and d.introduced_count == 5 and d.carried_over == []
    by = {c.category: c for c in d.introduced}
    assert by["command-injection"].cwe == "CWE-78" and by["command-injection"].max_severity_after == "high"
    assert by["code-injection"].cwe == "CWE-95" and by["sql-injection"].cwe == "CWE-89"
    assert by["path-traversal"].cwe == "CWE-22" and by["insecure-deserialization"].cwe == "CWE-502"
    for c in d.introduced:
        assert c.after_count == 1                                # engines agree on one instance each
        assert c.after[0].file.endswith(os.path.join("py_bad", "payroll.py")) and c.after[0].snippet


def test_clean_java_migration_introduces_nothing(fx):
    d = sast_diff(scan_cobol(fx("clean", "orig")), scan_java(fx("clean", "java_clean")))
    assert d.introduced == [] and d.exit_code == 0
    assert sast_diff(scan_cobol(fx("clean", "orig")), scan_java(fx("clean", "java_clean")),
                     min_severity="info").introduced == []


def test_bad_java_migration_is_detected(fx):
    d = sast_diff(scan_cobol(fx("clean", "orig")), scan_java(fx("clean", "java_bad")))
    assert cats(d.introduced) == {"command-injection"} and d.exit_code == 1
    f = d.introduced[0].after[0]
    assert f.cwe == "CWE-78" and f.severity == "high" and "Runtime.getRuntime().exec" in f.snippet


@pytest.mark.parametrize("scan,target", [(scan_python, "py_faithful"), (scan_java, "java_faithful")])
def test_faithful_migration_of_vulnerable_original_is_carried_over_not_introduced(fx, scan, target):
    before = scan_cobol(fx("vuln", "orig"))
    assert {f.category for f in before.findings} == VULN
    d = sast_diff(before, scan(fx("vuln", target)))
    assert d.introduced == [] and d.exit_code == 0
    assert cats(d.carried_over) == VULN                          # still reported
    assert d.removed == [] and d.increased == []
    assert "元から引き継いだ検出: 4 件（4 分類）" in d.verdict
    assert sast_diff(before, scan(fx("vuln", target)), strict_counts=True).exit_code == 0


def test_secret_literals_never_reach_the_report(fx):
    for rep in (scan_cobol(fx("vuln", "orig")), scan_python(fx("vuln", "py_faithful")),
                scan_java(fx("vuln", "java_faithful"))):
        assert any(f.category == "hardcoded-credentials" for f in rep.findings)
        cred = [f for f in rep.findings if f.category == "hardcoded-credentials"]
        assert all("EXAMPLE-NOT-A-SECRET" not in f.snippet for f in cred)


# -- tool statuses -----------------------------------------------------------------------------
def test_statuses_and_versions_are_recorded(fx):
    rep = scan_python(fx("clean", "py_bad"))
    assert [t.tool for t in rep.tools] == ["bandit", "semgrep", "toride-python"]
    assert rep.tool("toride-python").status == RAN
    for name, have in (("bandit", HAVE_BANDIT), ("semgrep", HAVE_SEMGREP)):
        st = rep.tool(name)
        if have:
            assert st.status == RAN, st.describe()
            assert st.version and any(ch.isdigit() for ch in st.version)
            assert st.findings > 0 and st.command and st.warnings == []
        else:
            assert st.status == SKIPPED and "未導入" in st.reason
    assert scan_cobol(fx("clean", "orig")).tools[0].status == RAN


@pytest.mark.skipif(not (HAVE_BANDIT and HAVE_SEMGREP), reason="needs bandit and semgrep")
def test_engines_are_labelled_and_duplicates_merged(fx):
    rep = scan_python(fx("clean", "py_bad"))
    cmd = [f for f in rep.findings if f.category == "command-injection" and f.severity != "info"]
    assert len(cmd) == 1                                         # three engines, one finding
    assert cmd[0].engines == ["bandit", "semgrep", "toride-python"]
    raw = sum(t.findings for t in rep.tools)
    assert raw > len(rep.findings)
    # bandit calls eval CWE-78; it must land in the same category as the other engines' CWE-95
    ev = [f for f in rep.findings if f.category == "code-injection"]
    assert len(ev) == 1 and "bandit" in ev[0].engines and ev[0].cwe == "CWE-95"
    # bandit's "import subprocess / pickle" notes are informational only
    notes = [f for f in rep.findings if f.tool == "bandit" and f.rule_id.startswith("B4")]
    assert notes and all(f.severity == "info" for f in notes)


def test_missing_tools_are_skipped_with_a_reason_and_fallback_still_detects(fx, no_tools):
    assert find_tool("bandit") is None and find_tool("semgrep") is None
    py = scan_python(fx("clean", "py_bad"))
    assert [(t.tool, t.status) for t in py.tools] == [
        ("bandit", SKIPPED), ("semgrep", SKIPPED), ("toride-python", RAN)]
    assert all("未導入" in t.reason and "スキップ" in t.reason for t in py.tools[:2])
    assert {f.tool for f in py.findings} == {"toride-python"}
    d = sast_diff(scan_cobol(fx("clean", "orig")), py)
    assert cats(d.introduced) == PY_BAD and d.exit_code == 1
    assert "動かなかった検査があります" in d.verdict and "bandit" in d.verdict and "semgrep" in d.verdict

    java = scan_java(fx("clean", "java_bad"))
    assert [(t.tool, t.status) for t in java.tools] == [("semgrep", SKIPPED), ("toride-java", RAN)]
    assert cats(sast_diff(scan_cobol(fx("clean", "orig")), java).introduced) == {"command-injection"}


def test_missing_tools_clean_and_faithful_cases_still_hold(fx, no_tools):
    clean = sast_diff(scan_cobol(fx("clean", "orig")), scan_python(fx("clean", "py_clean")))
    assert clean.introduced == [] and clean.exit_code == 0
    # a skipped tool is never a silent pass: the verdict says the check was narrower
    assert "注意" in clean.verdict and "未導入" in clean.verdict
    assert "実行した検査: toride-python" in clean.verdict
    for scan, target in ((scan_python, "py_faithful"), (scan_java, "java_faithful")):
        d = sast_diff(scan_cobol(fx("vuln", "orig")), scan(fx("vuln", target)))
        assert d.introduced == [] and cats(d.carried_over) == VULN
    assert sast_diff(scan_cobol(fx("clean", "orig")), scan_java(fx("clean", "java_clean"))).introduced == []


def test_tools_can_be_disabled_by_the_caller(fx):
    rep = scan_python(fx("clean", "py_clean"), use_bandit=False, use_semgrep=False)
    assert [(t.tool, t.status) for t in rep.tools] == [
        ("bandit", SKIPPED), ("semgrep", SKIPPED), ("toride-python", RAN)]
    assert all("無効" in t.reason for t in rep.tools[:2])


# -- semgrep: offline invocation --------------------------------------------------------------------
def test_semgrep_argv_is_offline_and_local_only():
    argv = semgrep_argv("semgrep", [runner.PYTHON_RULES], ["/src/a.py", "/src/b.py"])
    assert argv[:2] == ["semgrep", "scan"]
    assert "--metrics=off" in argv and "--disable-version-check" in argv and "--json" in argv
    configs = [argv[i + 1] for i, a in enumerate(argv) if a == "--config"]
    assert configs == [runner.PYTHON_RULES]
    for c in configs:
        assert os.path.isabs(c) and os.path.isfile(c) and c.startswith(runner.RULES_DIR + os.sep)
    assert not any(a.startswith(("p/", "r/")) or a == "auto" or "://" in a for a in argv)
    assert not any(a.startswith("--config=") for a in argv)
    assert argv[argv.index("--") + 1:] == ["/src/a.py", "/src/b.py"]       # targets cannot be read as options


@pytest.mark.parametrize("config", ["auto", "p/python", "r/python.lang.security", "p/owasp-top-ten",
                                    "https://semgrep.dev/c/p/python", "http://127.0.0.1/rules.yml",
                                    "/nonexistent/rules.yml", "rules"])
def test_semgrep_argv_refuses_registry_and_remote_configs(config):
    with pytest.raises(ValueError):
        semgrep_argv("semgrep", [config], ["a.py"])
    with pytest.raises(ValueError):
        semgrep_argv("semgrep", [], ["a.py"])


def test_semgrep_argv_refuses_a_local_non_rule_file(tmp_path):
    other = tmp_path / "notes.txt"
    other.write_text("x")
    with pytest.raises(ValueError):
        semgrep_argv("semgrep", [str(other)], ["a.py"])


def test_offline_env_blocks_proxies_and_drops_inherited_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("SEMGREP_APP_TOKEN", "EXAMPLE-NOT-A-SECRET")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:8080")
    monkeypatch.setenv("SEMGREP_SEND_METRICS", "on")
    env = runner.offline_env(str(tmp_path))
    assert env["SEMGREP_SEND_METRICS"] == "off" and env["SEMGREP_ENABLE_VERSION_CHECK"] == "0"
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        assert env[key] == "http://127.0.0.1:9"
    assert env["NO_PROXY"] == "" and "SEMGREP_APP_TOKEN" not in env
    assert env["SEMGREP_SETTINGS_FILE"].startswith(str(tmp_path)) and env["HOME"] == str(tmp_path)


SH = "#!/bin/sh\nPATH=/usr/bin:/bin\n"          # the fake tools need sleep / env / sed themselves
RECORDER = SH + """if [ "$1" = "--version" ]; then echo "9.9.9-fake"; exit 0; fi
{ for a in "$@"; do printf 'ARG %s\\n' "$a"; done; env | sed 's/^/ENV /'; } > "@LOG@"
echo '{"results": [], "errors": []}'
"""


def test_the_command_actually_executed_is_the_offline_one(fx, fake_tool, tmp_path):
    """Not only the argv builder: record what a (fake) semgrep really receives."""
    log = tmp_path / "semgrep.log"
    fake_tool("semgrep", RECORDER.replace("@LOG@", str(log)))
    rep = scan_python(fx("clean", "py_bad"), use_bandit=False)
    st = rep.tool("semgrep")
    assert st.status == RAN and st.version == "9.9.9-fake"
    lines = log.read_text().splitlines()
    args = [ln[4:] for ln in lines if ln.startswith("ARG ")]
    env = dict(ln[4:].split("=", 1) for ln in lines if ln.startswith("ENV ") and "=" in ln)
    assert args[0] == "scan" and "--metrics=off" in args and "--disable-version-check" in args
    assert [args[i + 1] for i, a in enumerate(args) if a == "--config"] == [runner.PYTHON_RULES]
    assert args[-1].endswith(os.path.join("py_bad", "payroll.py")) and os.path.isabs(args[-1])
    assert env["SEMGREP_SEND_METRICS"] == "off" and env["SEMGREP_ENABLE_VERSION_CHECK"] == "0"
    assert env["HTTPS_PROXY"] == "http://127.0.0.1:9" and env["https_proxy"] == "http://127.0.0.1:9"
    assert not any(k in env for k in ("GITHUB_TOKEN", "GH_TOKEN", "AWS_SECRET_ACCESS_KEY", "SEMGREP_APP_TOKEN"))
    assert "--metrics=off" in st.command                         # the report keeps the audit trail


@pytest.mark.skipif(not HAVE_SEMGREP, reason="needs semgrep")
@pytest.mark.parametrize("rules,language,sample", [
    (runner.PYTHON_RULES, "python", ("clean", "py_bad", "payroll.py")),
    (runner.JAVA_RULES, "java", ("clean", "java_bad", "Main.java")),
])
def test_bundled_rules_load_and_run_offline_with_real_semgrep(fx, rules, language, sample):
    status, findings = runner.run_semgrep([fx(*sample)], rules, language)
    assert status.status == RAN, status.describe()
    assert status.warnings == [] and findings
    assert all(f.tool == "semgrep" and f.cwe.startswith("CWE-") and f.rule_id.startswith("toride-") for f in findings)
    assert all(f.category != "uncategorized" and os.path.isabs(f.file) for f in findings)


def test_every_bundled_semgrep_rule_has_cwe_metadata():
    # the rule files are plain YAML; check ids / metadata textually (stdlib has no YAML parser)
    for path, prefix in ((runner.PYTHON_RULES, "toride-py-"), (runner.JAVA_RULES, "toride-java-")):
        text = open(path, encoding="utf-8").read()
        blocks = text.split("\n  - id: ")[1:]
        assert len(blocks) >= 12
        ids = [b.splitlines()[0].strip() for b in blocks]
        assert len(set(ids)) == len(ids) and all(i.startswith(prefix) for i in ids)
        for b in blocks:
            assert 'metadata: {cwe: "CWE-' in b and "toride-severity: " in b and "message: " in b
        assert "registry" in text.split("rules:")[0]             # header says they are local, own rules


# -- failures are reported, not hidden -------------------------------------------------------------------
def test_tool_timeout_is_a_failure_and_fallback_still_reports(fx, fake_tool):
    fake_tool("semgrep", SH + 'if [ "$1" = "--version" ]; then echo fake; exit 0; fi\nsleep 30\n')
    fake_tool("bandit", SH + 'if [ "$1" = "--version" ]; then echo fake; exit 0; fi\nsleep 30\n')
    rep = scan_python(fx("clean", "py_bad"), timeout=1)
    assert rep.tool("semgrep").status == FAILED and "時間切れ" in rep.tool("semgrep").reason
    assert rep.tool("bandit").status == FAILED and "時間切れ" in rep.tool("bandit").reason
    assert rep.tool("toride-python").status == RAN
    d = sast_diff(scan_cobol(fx("clean", "orig")), rep)
    assert cats(d.introduced) == PY_BAD and "時間切れ" in d.verdict


def test_tool_garbage_output_and_error_exit_are_failures(fx, fake_tool):
    fake_tool("bandit", SH + 'if [ "$1" = "--version" ]; then echo fake; exit 0; fi\necho "not json"; exit 3\n')
    fake_tool("semgrep", SH + 'if [ "$1" = "--version" ]; then echo fake; exit 0; fi\n'
                         'echo \'{"results": [], "errors": [{"level": "error", "type": "Rule parse error", '
                         '"message": "bad rule"}]}\'; exit 2\n')
    rep = scan_python(fx("clean", "py_clean"))
    assert rep.tool("bandit").status == FAILED and "JSON" in rep.tool("bandit").reason
    assert rep.tool("semgrep").status == FAILED and "bad rule" in rep.tool("semgrep").reason
    assert any("bandit" in p for p in rep.problems()) and any("semgrep" in p for p in rep.problems())


def test_unparsable_python_is_a_warning_not_a_silent_pass(tmp_path, no_tools):
    (tmp_path / "bad.py").write_text("def f(:\n    pass\n")
    (tmp_path / "ok.py").write_text("import os\ndef f(x):\n    os.system(x)\n")
    rep = scan_python(str(tmp_path))
    st = rep.tool("toride-python")
    assert st.status == RAN and len(st.warnings) == 1 and "bad.py" in st.warnings[0]
    assert [f.category for f in rep.findings] == ["command-injection"]
    assert any("bad.py" in p for p in rep.problems())


# -- files -------------------------------------------------------------------------------------------------
def test_collect_files_and_scan_paths(fx, tmp_path, no_tools):
    with pytest.raises(FileNotFoundError):
        scan_cobol(str(tmp_path / "missing"))
    (tmp_path / "pkg" / "__pycache__").mkdir(parents=True)
    (tmp_path / "pkg" / "__pycache__" / "x.py").write_text("eval(input())\n")
    (tmp_path / "pkg" / "a.py").write_text("eval(input())\n")
    (tmp_path / "pkg" / "B.java").write_text('class B { void f(String n) throws Exception { Runtime.getRuntime().exec("x" + n); } }\n')
    (tmp_path / "pkg" / "C.CBL").write_text('       PROCEDURE DIVISION.\n           CALL "SYSTEM" USING "date".\n')
    (tmp_path / "pkg" / "notes.txt").write_text("eval(input())\n")
    rep = scan_paths(str(tmp_path))
    assert rep.language == "mixed" and sorted(os.path.basename(f) for f in rep.files) == ["B.java", "C.CBL", "a.py"]
    assert sorted({f.tool for f in rep.findings}) == ["toride-cobol", "toride-java", "toride-python"]
    assert {t.language for t in rep.tools} == {"cobol", "python", "java"}
    empty = scan_paths(str(tmp_path / "pkg" / "notes.txt"))
    assert empty.files == [] and empty.findings == [] and empty.problems()
    one = scan_python(os.path.join(str(tmp_path), "pkg", "a.py"))
    assert len(one.files) == 1 and scan_python([]).tool("toride-python").status == SKIPPED


def test_report_from_real_scan_round_trips_through_json(fx):
    rep = scan_python(fx("vuln", "py_faithful"))
    again = type(rep).from_json(rep.to_json())
    assert again == rep and json.loads(rep.to_json())["findings"]
