"""採点: 式どおりであること、単調であること、緊急トラックの順序。"""
import random

import pytest

from toride.shield import questions as Q
from toride.shield import scoring as S
from toride.shield.plugin import build_result


def extreme_answers(pick):
    """各質問で pick(choices) の選択肢を選ぶ（尋ねる対象の質問だけ）。"""
    answers = {}
    for q in Q.QUESTIONS:
        if S.is_applicable(q, answers):
            answers[q["id"]] = pick(q["choices"])["id"]
    return answers


def safest():
    return extreme_answers(lambda cs: min(cs, key=lambda c: c["risk"]))


def riskiest():
    return extreme_answers(lambda cs: max(cs, key=lambda c: c["risk"]))


def random_answers(rng):
    answers = {}
    for q in Q.QUESTIONS:
        if rng.random() < 0.1:
            continue                                   # 未回答
        if S.is_applicable(q, answers):
            answers[q["id"]] = rng.choice(S.choices_for(q))["id"]
    return answers


def test_all_safe_scores_100_with_no_actions():
    a = S.evaluate(safest())
    assert a.score == 100 and a.points == 0
    assert a.actions == [] and not a.emergency
    assert all(c.score == 100 for c in a.categories)
    r = build_result(a)
    assert r.ok and r.findings == []


def test_all_risky_scores_low_and_is_emergency():
    a = S.evaluate(riskiest())
    assert a.score <= 10
    assert a.emergency
    assert all(c.score <= 40 for c in a.categories)
    assert not build_result(a).ok


def test_empty_answers_are_unanswered_not_safe_looking():
    a = S.evaluate({})
    assert a.answered == 0 and a.unanswered == a.total
    r = build_result(a)
    assert "暫定" in r.summary and r.metrics["未回答"] == a.total


def test_formula_matches_documentation():
    """リスク点 = weight × risk、スコア = round(100 × (1 − Σ点 / Σ最大点))、分母は全質問で固定。"""
    answers = {"pw_reuse": "most", "pw_length": "8to11", "dev_lock": "unknown"}
    a = S.evaluate(answers)
    by = {s.id: s for s in a.questions}
    assert by["pw_reuse"].points == 3 * 3
    assert by["pw_length"].points == 2 * 2
    assert by["dev_lock"].points == 3 * 2 and by["dev_lock"].state == S.UNKNOWN
    total_max = sum(q["weight"] * 3 for q in Q.QUESTIONS)
    assert a.max_points == total_max
    assert a.points == 9 + 4 + 6
    assert a.score == round(100 * (1 - 19 / total_max))
    pw = next(c for c in a.categories if c.id == "password")
    pw_max = sum(q["weight"] * 3 for q in Q.QUESTIONS if q["category"] == "password")
    assert (pw.points, pw.max_points, pw.score) == (13, pw_max, round(100 * (1 - 13 / pw_max)))
    assert sum(c.points for c in a.categories) == a.points
    assert sum(c.max_points for c in a.categories) == a.max_points


def test_action_priority_is_risk_times_ease_and_sorted():
    a = S.evaluate(riskiest())
    assert a.actions
    for x in a.actions:
        assert x.ease == 4 - x.effort
        assert x.priority == x.risk * x.ease
        assert 1 <= x.risk <= 9
        assert x.severity == ("high" if x.risk >= 6 else "medium" if x.risk >= 3 else "low")
    pr = [x.priority for x in a.actions]
    assert pr == sorted(pr, reverse=True)
    assert len({x.id for x in a.actions}) == len(a.actions), "同じ行動は 1 回だけ"


def test_action_risk_is_max_over_triggers():
    # PW_MANAGER は pw_reuse(w3) と pw_store(w2) の両方から出る → 大きいほうを採る
    a = S.evaluate({"pw_reuse": "some", "pw_store": "plain"})
    act = next(x for x in a.actions if x.id == "PW_MANAGER")
    assert act.risk == max(3 * 2, 2 * 3) and set(act.questions) == {"pw_reuse", "pw_store"}


def _points(a):
    return a.points, {c.id: c.points for c in a.categories}


def _assert_not_riskier(safer, riskier, ctx):
    ps, cs = _points(safer)
    pr, cr = _points(riskier)
    assert ps <= pr, ctx
    assert safer.score >= riskier.score, ctx
    for cid in cs:
        assert cs[cid] <= cr[cid], (ctx, cid)


@pytest.mark.parametrize("base_name", ["safest", "riskiest"])
def test_monotone_single_change_from_extremes(base_name):
    """1 問だけをより安全な選択肢に変えても、総合・カテゴリのリスクは決して増えない。"""
    base = {"safest": safest, "riskiest": riskiest}[base_name]()
    for q in Q.QUESTIONS:
        choices = S.choices_for(q)
        for hi in choices:
            for lo in choices:
                if lo["risk"] >= hi["risk"]:
                    continue
                a_hi = S.evaluate({**base, q["id"]: hi["id"]})
                a_lo = S.evaluate({**base, q["id"]: lo["id"]})
                _assert_not_riskier(a_lo, a_hi, (q["id"], lo["id"], hi["id"]))


def test_monotone_randomized():
    """ランダムな回答（未回答・わからない・条件付き質問の答えの残りを含む）でも単調。種は固定。"""
    rng = random.Random(20261201)
    checked = 0
    for _ in range(400):
        base = random_answers(rng)
        # 条件付き質問の答えが残っている場合も試す（親を変えると有効・無効が切り替わる）
        for q in Q.QUESTIONS:
            if "requires" in q and rng.random() < 0.5:
                base[q["id"]] = rng.choice(S.choices_for(q))["id"]
        q = rng.choice(Q.QUESTIONS)
        c1, c2 = rng.sample(S.choices_for(q), 2)
        if c1["risk"] == c2["risk"]:
            continue
        lo, hi = sorted((c1, c2), key=lambda c: c["risk"])
        _assert_not_riskier(S.evaluate({**base, q["id"]: lo["id"]}),
                            S.evaluate({**base, q["id"]: hi["id"]}), (q["id"], lo["id"], hi["id"], base))
        checked += 1
    assert checked > 200


def test_unanswered_counts_as_zero_points():
    """未回答は 0 点として数える（文書どおり）。安全な回答と同じ点で、危険な回答より低い。"""
    q = Q.QUESTIONS[0]
    worst = max(q["choices"], key=lambda c: c["risk"])["id"]
    assert S.evaluate({}).points == 0 < S.evaluate({q["id"]: worst}).points


def test_follow_up_not_asked_uses_else_risk():
    a = S.evaluate({"mfa_main": "none"})
    by = {s.id: s for s in a.questions}
    assert by["mfa_method"].state == S.IMPLIED and by["mfa_method"].risk == 3
    assert by["mfa_backup"].state == S.IMPLIED and by["mfa_backup"].risk == 3
    # 2 段階認証を使っていない人は、どの使い方をしている人よりも安全と評価されない
    worst_user = S.evaluate({"mfa_main": "some", "mfa_method": "sms", "mfa_backup": "no"})
    assert a.points >= worst_user.points
    # 答えが残っていても、尋ねない質問の答えは使わない
    b = S.evaluate({"mfa_main": "none", "mfa_method": "passkey", "mfa_backup": "safe"})
    assert b.points == a.points


def test_invalid_answers_are_rejected():
    with pytest.raises(ValueError, match="知らない質問"):
        S.evaluate({"no_such_question": "x"})
    with pytest.raises(ValueError, match="知らない選択肢"):
        S.evaluate({"pw_reuse": "definitely"})
    with pytest.raises(ValueError):
        S.evaluate(["pw_reuse"])  # type: ignore[arg-type]


# --------------------------------------------------------------------------- 緊急トラック
@pytest.mark.parametrize("choice", Q.EMERGENCY_CHOICES)
def test_emergency_checklist_comes_first_in_order(choice):
    answers = riskiest()
    answers[Q.EMERGENCY_QUESTION] = choice
    r = build_result(S.evaluate(answers))
    n = len(Q.EMERGENCY_STEPS)
    head = r.findings[:n]
    assert [f.id for f in head] == [f"SHIELD-EMERG-{i:02d}" for i in range(1, n + 1)]
    assert all(f.severity == "high" for f in head)
    for f, step in zip(head, Q.EMERGENCY_STEPS):
        assert step["title"] in f.title and f.fix.startswith("1. ")
    assert not any(f.id.startswith("SHIELD-EMERG") for f in r.findings[n:])
    assert len(r.findings) > n, "緊急の後に通常の行動が続く"
    assert r.summary.startswith("【緊急】")
    assert r.tables[0].title.startswith("最初の 24 時間")
    assert [row[0] for row in r.tables[0].rows] == list(range(1, n + 1))
    assert r.metrics["緊急トラック"] is True and not r.ok


def test_emergency_order_is_verify_then_mail_then_service_then_money():
    titles = [s["title"] for s in Q.EMERGENCY_STEPS]

    def pos(word):
        return next(i for i, t in enumerate(titles) if word in t)

    assert pos("本物か") == 0
    assert pos("メールアカウント") < pos("漏洩した（かもしれない）サービス") < pos("同じ・似たパスワード")
    assert pos("同じ・似たパスワード") < pos("カード・口座") < pos("記録")


@pytest.mark.parametrize("choice", ["no", "past", "unknown"])
def test_no_emergency_track_otherwise(choice):
    answers = safest()
    answers[Q.EMERGENCY_QUESTION] = choice
    r = build_result(S.evaluate(answers))
    assert not any(f.id.startswith("SHIELD-EMERG") for f in r.findings)
    assert r.metrics["緊急トラック"] is False


def test_emergency_even_when_everything_else_is_safe():
    answers = safest()
    answers[Q.EMERGENCY_QUESTION] = "yes"
    r = build_result(S.evaluate(answers))
    assert r.findings[0].id == "SHIELD-EMERG-01" and not r.ok


def test_findings_follow_priority_order_and_have_fix():
    a = S.evaluate(riskiest() | {Q.EMERGENCY_QUESTION: "no"})
    r = build_result(a)
    assert [f.id for f in r.findings] == [f"SHIELD-{x.id}" for x in a.actions]
    for f in r.findings:
        assert f.fix.startswith("1. ") and f.detail and f.location.startswith("質問: ")
