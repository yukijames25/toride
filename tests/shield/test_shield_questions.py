"""質問票データの構造を確かめる。"""
import re

import pytest

from toride.shield import questions as Q
from toride.shield import scoring as S

QIDS = [q["id"] for q in Q.QUESTIONS]


def test_question_count_and_unique_ids():
    assert 25 <= len(Q.QUESTIONS) <= 35
    assert len(set(QIDS)) == len(QIDS)


def test_every_category_has_questions_and_questions_are_grouped():
    seen = [q["category"] for q in Q.QUESTIONS]
    assert set(seen) == set(Q.CATEGORIES)
    # カテゴリごとにまとまって並び、CATEGORIES の順である
    order = list(dict.fromkeys(seen))
    assert order == list(Q.CATEGORIES)
    for cat in Q.CATEGORIES:
        idx = [i for i, c in enumerate(seen) if c == cat]
        assert idx == list(range(idx[0], idx[-1] + 1)), cat


@pytest.mark.parametrize("q", Q.QUESTIONS, ids=QIDS)
def test_question_structure(q):
    assert set(q) <= {"id", "category", "weight", "text", "help", "choices", "requires", "else_risk"}
    assert re.fullmatch(r"[a-z][a-z0-9_]*", q["id"])
    assert q["category"] in Q.CATEGORIES
    assert q["weight"] in (1, 2, 3)
    assert q["text"].strip().endswith(("？", "?", "）"))
    assert q["help"].strip()
    choices = q["choices"]
    assert len(choices) >= 2
    ids = [c["id"] for c in choices]
    assert len(set(ids)) == len(ids)
    assert Q.UNKNOWN_ID not in ids          # 「わからない」は自動で足す
    for c in choices:
        assert set(c) == {"id", "label", "risk", "actions"}
        assert c["label"].strip()
        assert c["risk"] in (0, 1, 2, 3)
        assert isinstance(c["actions"], list)
    risks = [c["risk"] for c in choices]
    assert min(risks) == 0, "安全な選択肢が必要"
    assert max(risks) >= 1, "危険な選択肢が必要"


@pytest.mark.parametrize("q", Q.QUESTIONS, ids=QIDS)
def test_every_risky_choice_maps_to_an_action(q):
    for c in S.choices_for(q):                       # 「わからない」も含む
        for a in c["actions"]:
            assert a in Q.ACTIONS, f"{q['id']}/{c['id']}: 未定義の行動 {a}"
        if c["risk"] > 0:
            assert c["actions"], f"{q['id']}/{c['id']}: 危険な選択肢に行動がない"
        else:
            assert not c["actions"], f"{q['id']}/{c['id']}: 安全な選択肢に行動が付いている"


@pytest.mark.parametrize("q", Q.QUESTIONS, ids=QIDS)
def test_unknown_choice_is_always_available(q):
    cm = S.choice_map(q)
    assert cm[Q.UNKNOWN_ID]["label"] == "わからない"
    assert 1 <= cm[Q.UNKNOWN_ID]["risk"] <= max(c["risk"] for c in q["choices"])


@pytest.mark.parametrize("aid", list(Q.ACTIONS))
def test_action_structure(aid):
    a = Q.ACTIONS[aid]
    assert set(a) == {"title", "why", "steps", "effort"}
    assert a["title"].strip() and a["why"].strip()
    assert a["effort"] in Q.EFFORT_LABELS
    assert 2 <= len(a["steps"]) <= 7
    assert all(isinstance(s, str) and s.strip() for s in a["steps"])
    # 「なぜ大事か」は 1〜3 文の短い説明
    assert 1 <= a["why"].count("。") <= 3


def test_every_action_is_reachable():
    used = {a for q in Q.QUESTIONS for c in q["choices"] for a in c["actions"]}
    assert used == set(Q.ACTIONS)


def test_requires_refer_to_earlier_questions_and_valid_choices():
    pos = {qid: i for i, qid in enumerate(QIDS)}
    qs = S.question_by_id()
    for q in Q.QUESTIONS:
        for parent, allowed in q.get("requires", {}).items():
            assert pos[parent] < pos[q["id"]], "親の質問は先に尋ねる"
            assert "requires" not in qs[parent], "入れ子の条件は使わない"
            assert allowed and set(allowed) <= set(S.choice_map(qs[parent]))
        for cid, risk in q.get("else_risk", {}).items():
            (parent,) = q["requires"]
            assert cid in S.choice_map(qs[parent]) and cid not in q["requires"][parent]
            assert risk in (0, 1, 2, 3)


def test_else_risk_keeps_scoring_monotone_by_construction():
    """尋ねない場合に数える risk は、親の答えの安全さの順序と矛盾しない。

    親の選択肢 b（子を尋ねない）と a（子を尋ねる）について:
      risk(a) < risk(b) なら 子の最悪 risk <= else_risk(b)
      risk(b) < risk(a) なら else_risk(b) <= 子の最良 risk (=0)
    """
    qs = S.question_by_id()
    for q in Q.QUESTIONS:
        if "requires" not in q:
            continue
        (parent, allowed), = q["requires"].items()
        pm = S.choice_map(qs[parent])
        worst = max(c["risk"] for c in S.choices_for(q))
        for b, cb in pm.items():
            if b in allowed:
                continue
            implied = q.get("else_risk", {}).get(b, 0)
            for a in allowed:
                if pm[a]["risk"] < cb["risk"]:
                    assert worst <= implied, (q["id"], a, b)
                if cb["risk"] < pm[a]["risk"]:
                    assert implied == 0, (q["id"], a, b)


def test_no_question_asks_for_secrets():
    """実際のパスワード・メールアドレスなどを入力させる質問がない（選択肢で答えるだけ）。"""
    banned = ("入力してください", "教えてください", "記入してください", "書いてください")
    for q in Q.QUESTIONS:
        assert not any(b in q["text"] for b in banned), q["id"]
        assert q["choices"], q["id"]


def test_emergency_data():
    qs = S.question_by_id()
    assert Q.EMERGENCY_QUESTION in qs
    assert set(Q.EMERGENCY_CHOICES) <= {c["id"] for c in qs[Q.EMERGENCY_QUESTION]["choices"]}
    assert 6 <= len(Q.EMERGENCY_STEPS) <= 10
    for s in Q.EMERGENCY_STEPS:
        assert set(s) == {"title", "detail", "steps"}
        assert s["title"].strip() and s["detail"].strip() and len(s["steps"]) >= 2
