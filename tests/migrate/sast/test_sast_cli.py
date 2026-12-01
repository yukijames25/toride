import json
import os
import subprocess
import sys

from toride.migrate.sast.__main__ import main

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def test_exit_0_when_nothing_is_introduced(fx, capsys):
    assert main(["--before", fx("clean", "orig"), "--after", fx("clean", "py_clean")]) == 0
    out = capsys.readouterr().out
    assert out.startswith("新しく持ち込まれた検出: 0 件（検査ツールの既知パターンの範囲で")


def test_exit_1_when_something_is_introduced_and_json_is_written(fx, capsys, tmp_path):
    out_file = tmp_path / "out.json"
    code = main(["--before", fx("clean", "orig", "PAYROLL.cob"), "--after", fx("clean", "py_bad"),
                 "--json", str(out_file)])
    assert code == 1
    out = capsys.readouterr().out
    assert "[持ち込み] CWE-78" in out and "[持ち込み] CWE-89" in out
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert set(data) == {"diff", "before", "after"}
    assert data["diff"]["exit_code"] == 1
    assert set(data["diff"]["introduced_categories"]) == {
        "command-injection", "path-traversal", "insecure-deserialization", "code-injection", "sql-injection"}
    assert data["before"]["language"] == "cobol" and data["after"]["language"] == "python"
    assert [t["tool"] for t in data["after"]["tools"]] == ["bandit", "semgrep", "toride-python"]


def test_exit_0_for_carried_over_and_both_languages_in_one_after_dir(fx, capsys):
    code = main(["--before", fx("vuln", "orig"), "--after", fx("vuln", "py_faithful"), fx("vuln", "java_faithful")])
    assert code == 0
    out = capsys.readouterr().out
    assert "[引き継ぎ] CWE-78" in out and "[持ち込み]" not in out and "元から引き継いだ検出" in out


def test_exit_2_on_setup_errors(fx, capsys, tmp_path):
    assert main(["--before", str(tmp_path / "nope"), "--after", fx("clean", "py_clean")]) == 2
    assert "設定エラー" in capsys.readouterr().err
    (tmp_path / "empty").mkdir()
    assert main(["--before", fx("clean", "orig"), "--after", str(tmp_path / "empty")]) == 2
    captured = capsys.readouterr()
    assert "判定できません" in captured.out and "設定エラー" in captured.err
    assert "0 件（検査" not in captured.out                     # an empty scan is never reported as clean
    assert main(["--before", str(tmp_path / "empty"), "--after", fx("clean", "py_clean")]) == 2
    capsys.readouterr()
    assert main(["--before", fx("clean", "orig"), "--after", fx("clean", "py_clean"),
                 "--json", str(tmp_path / "no-such-dir" / "out.json")]) == 2


def test_require_tools_turns_a_skipped_tool_into_a_setup_error(fx, capsys, no_tools):
    args = ["--before", fx("clean", "orig"), "--after", fx("clean", "py_clean")]
    assert main(args) == 0
    assert "未導入" in capsys.readouterr().out
    assert main(args + ["--require-tools"]) == 2
    assert "--require-tools" in capsys.readouterr().err


def test_min_severity_and_strict_counts_options(fx, capsys, tmp_path):
    after = tmp_path / "m.py"
    after.write_text("def f(x):\n    balance = float(x) * 1.05\n    return balance\n")
    base = ["--before", fx("clean", "orig"), "--after", str(after)]
    assert main(base) == 0                                       # info only: listed, not judged
    assert "参考" in capsys.readouterr().out
    assert main(base + ["--min-severity", "info"]) == 1


def test_module_entry_point(fx):
    cp = subprocess.run([sys.executable, "-m", "toride.migrate.sast", "--before", fx("clean", "orig"),
                         "--after", fx("clean", "java_bad")], capture_output=True, text=True, cwd=ROOT)
    assert cp.returncode == 1, cp.stderr
    assert "新しく持ち込まれた検出: 1 件" in cp.stdout and "CWE-78" in cp.stdout
    cp = subprocess.run([sys.executable, "-m", "toride.migrate.sast"], capture_output=True, text=True, cwd=ROOT)
    assert cp.returncode == 2                                    # argparse usage error
