"""プラグインの入口: 対話なしの一気通貫、対話、ファイルの権限。"""
import argparse
import json
import os
import stat
import subprocess
import sys

import pytest

from toride.core.result import PluginResult, load_results
from toride.shield import plugin
from toride.shield import questions as Q
from toride.shield import scoring as S

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX のファイル権限")


@pytest.fixture(autouse=True)
def _restore_umask():
    old = os.umask(0o022)
    os.umask(old)
    yield
    os.umask(old)


def make_args(**kw):
    ap = argparse.ArgumentParser()
    plugin.add_arguments(ap)
    ns = ap.parse_args([])
    ns.out = None
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_contract():
    assert plugin.NAME == "shield" and isinstance(plugin.HELP, str) and plugin.HELP
    assert callable(plugin.add_arguments) and callable(plugin.run)


def test_example_file_is_complete_valid_and_private(tmp_path, capsys):
    path = tmp_path / "answers.json"
    r = plugin.run(make_args(example=str(path)))
    assert isinstance(r, PluginResult) and r.ok
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert set(doc["_guide"]) == {q["id"] for q in Q.QUESTIONS}
    a = S.evaluate(plugin.load_answers(str(path)))
    assert a.unanswered == 0, "例は、尋ねる対象の質問すべてに答えている"
    assert "0600" in capsys.readouterr().out
    if os.name == "posix":
        assert mode(path) == 0o600


@posix_only
def test_example_overwrite_tightens_existing_permissions(tmp_path):
    path = tmp_path / "answers.json"
    path.write_text("{}")
    os.chmod(path, 0o644)
    plugin.run(make_args(example=str(path)))
    assert mode(path) == 0o600


def test_non_interactive_run_in_process(tmp_path, capsys):
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps({"answers": {"pw_reuse": "most", "mfa_main": "none", "br_notice": "yes"}}), encoding="utf-8")
    out = tmp_path / "run"
    out.mkdir()
    r = plugin.run(make_args(answers=str(ans), out=str(out)))
    assert isinstance(r, PluginResult) and r.plugin == "shield" and not r.ok
    assert r.findings[0].id == "SHIELD-EMERG-01"
    assert {"SHIELD-PW_UNIQUE", "SHIELD-MFA_ENABLE"} <= {f.id for f in r.findings}
    assert any(t.title == "カテゴリ別スコア" and len(t.rows) == len(Q.CATEGORIES) for t in r.tables)
    assert r.metrics["総合スコア"] == S.evaluate({"pw_reuse": "most", "mfa_main": "none", "br_notice": "yes"}).score
    assert r.metrics["外部への送信"] == "なし"
    plan = out / r.artifacts["行動計画（チェックリスト）"]
    text = plan.read_text(encoding="utf-8")
    assert "最初の 24 時間" in text and "- [ ] " in text
    printed = capsys.readouterr().out
    assert "どこにも送信されません" in printed and "0600" in printed
    assert "どこにも送信されません" in r.summary
    if os.name == "posix":
        assert mode(plan) == 0o600
        assert mode(out) == 0o700
    # JSON に保存して読み戻せる
    r.save(str(out))
    assert load_results(str(out))[0].to_dict() == r.to_dict()


def test_bad_answers_file_exits_with_message(tmp_path, capsys):
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps({"answers": {"pw_reuse": "nope"}}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        plugin.run(make_args(answers=str(ans)))
    assert exc.value.code == 2
    assert "知らない選択肢" in capsys.readouterr().err


def test_cli_end_to_end_non_interactive(tmp_path):
    """toride shield --example → --answers を、別プロセスで最後まで（結果 JSON まで）。"""
    env = dict(os.environ, PYTHONPATH=REPO, PYTHONIOENCODING="utf-8")
    ans = tmp_path / "answers.json"
    out1, out2 = tmp_path / "run1", tmp_path / "run2"
    p = subprocess.run([sys.executable, "-m", "toride.cli", "shield", "--example", str(ans),
                        "--out", str(out1), "--no-html"],
                       cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert p.returncode == 0, p.stderr
    p = subprocess.run([sys.executable, "-m", "toride.cli", "shield", "--answers", str(ans),
                        "--out", str(out2), "--no-html"],
                       cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL, timeout=120)
    assert p.returncode in (0, 1), p.stderr          # 1 = 重要度「高」の指摘あり
    assert "どこにも送信されません" in p.stdout
    (res,) = load_results(str(out2))
    assert res.plugin == "shield" and res.findings and res.tables
    assert (p.returncode == 0) == res.ok
    assert (out2 / "shield-plan.md").exists()
    if os.name == "posix":
        assert mode(out2 / "shield.result.json") == 0o600, "結果 JSON も本人だけが読める"


# --------------------------------------------------------------------------- 対話
def scripted(lines):
    it = iter(lines)
    prompts = []

    def inp(prompt):
        prompts.append(prompt)
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    return inp, prompts


def test_interview_all_first_choices():
    out = []
    inp, prompts = scripted(["1"] * 100)
    answers, quit_early = plugin.interview(inp, out.append)
    assert not quit_early
    a = S.evaluate(answers)
    assert a.unanswered == 0 and a.score == 100
    assert len(prompts) == a.asked
    text = "\n".join(out)
    assert "どこにも送信されません" in text and "わからない" in text
    for name in Q.CATEGORIES.values():
        assert name in text


def test_interview_quit_midway_keeps_answers():
    inp, _ = scripted(["2", "1", "q"])
    answers, quit_early = plugin.interview(inp, lambda s: None)
    assert quit_early and list(answers) == [Q.QUESTIONS[0]["id"], Q.QUESTIONS[1]["id"]]
    r = plugin.build_result(S.evaluate(answers), quit_early=True)
    assert r.metrics["途中で終了"] is True and "暫定" in r.summary


def test_interview_eof_is_quit():
    inp, _ = scripted(["1"])
    answers, quit_early = plugin.interview(inp, lambda s: None)
    assert quit_early and len(answers) == 1


def test_interview_unknown_invalid_input_and_back():
    q0 = Q.QUESTIONS[0]
    unknown_no = str(len(q0["choices"]) + 1)
    out = []
    # 無効な入力 → 再質問、最初の質問で b → 注意、「わからない」→ 次へ、b で戻って 1 に変更、q
    inp, _ = scripted(["0", "abc", "99", "b", unknown_no, "b", "１", "q"])
    answers, quit_early = plugin.interview(inp, out.append)
    assert quit_early and answers == {q0["id"]: q0["choices"][0]["id"]}
    assert any("番号" in line and "入力してください" in line for line in out)

    inp, _ = scripted([unknown_no, "q"])
    answers, _ = plugin.interview(inp, lambda s: None)
    assert answers == {q0["id"]: Q.UNKNOWN_ID}


def test_interview_skips_follow_ups_when_not_applicable():
    asked = []

    def inp(prompt):
        return "1"

    def out(line):
        if line.startswith("["):
            asked.append(line)

    # mfa_main に「使っていない」(3 番目) と答えると、方法とバックアップは尋ねない
    idx = [q["id"] for q in Q.QUESTIONS].index("mfa_main")
    replies = iter(["1"] * idx + ["3"] + ["1"] * 100)
    answers, _ = plugin.interview(lambda p: next(replies), out)
    assert answers["mfa_main"] == "none"
    assert "mfa_method" not in answers and "mfa_backup" not in answers
    qs = S.question_by_id()
    assert not any(qs["mfa_method"]["text"] in line for line in asked)
