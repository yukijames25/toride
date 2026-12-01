"""shield の採点。式は単純で、すべてここにある（docs/SHIELD.md にも同じ式を書く）。

  質問ごとのリスク点   = weight(1..3) × risk(0..3)            … 最大 weight × 3
  カテゴリのスコア     = round(100 × (1 − Σリスク点 / Σ最大点))  … そのカテゴリの全質問で合計
  総合スコア           = 同じ式を全質問で（カテゴリの平均ではなく、重み付きの合計）
  行動のリスク         = その行動を引き起こした回答の リスク点 の最大（1..9）
  行動の優先度         = リスク × 手軽さ（手軽さ = 4 − effort。5 分 = 3、30 分 = 2、1 時間以上 = 1）
  重要度               = リスク 6 以上: high／3〜5: medium／1〜2: low

分母は「全質問の最大点」で固定する。未回答・該当なしは 0 点として数える（＝安全とは限らないので、
未回答の数は必ず表示する）。分母が固定なので、「より安全な選択肢に変えるとリスクが増える」ことは起きない。
親の質問の答えによって尋ねない質問は、質問データの else_risk（省略時 0）を数える。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from toride.shield import questions as Q

MAX_RISK = 3

ANSWERED = "answered"        # 選択肢を選んだ
UNKNOWN = "unknown"          # 「わからない」
IMPLIED = "implied"          # 親の答えにより尋ねない（else_risk を数える）
UNANSWERED = "unanswered"    # 未回答（途中終了・回答ファイルに無い）


def _severity(risk: int) -> str:
    if risk >= 6:
        return "high"
    if risk >= 3:
        return "medium"
    return "low"


def choices_for(q: dict) -> list[dict]:
    """質問の選択肢 +「わからない」。わからない = risk min(2, 最大)、行動は最も危険な選択肢と同じ。"""
    choices = list(q["choices"])
    if any(c["id"] == Q.UNKNOWN_ID for c in choices):
        return choices
    top = max(c["risk"] for c in choices)
    actions: list[str] = []
    for c in choices:
        if c["risk"] == top:
            for a in c["actions"]:
                if a not in actions:
                    actions.append(a)
    choices.append({"id": Q.UNKNOWN_ID, "label": Q.UNKNOWN_LABEL, "risk": min(Q.UNKNOWN_RISK, top), "actions": actions})
    return choices


def choice_map(q: dict) -> dict[str, dict]:
    return {c["id"]: c for c in choices_for(q)}


def question_by_id() -> dict[str, dict]:
    return {q["id"]: q for q in Q.QUESTIONS}


def is_applicable(q: dict, answers: dict[str, str]) -> bool:
    """requires をすべて満たすときだけ尋ねる。"""
    for parent, allowed in q.get("requires", {}).items():
        if answers.get(parent) not in allowed:
            return False
    return True


def _parents_answered(q: dict, answers: dict[str, str]) -> bool:
    return all(p in answers for p in q.get("requires", {}))


def validate_answers(answers: object) -> dict[str, str]:
    """回答 {質問 id: 選択肢 id} を検証する。知らない id は ValueError（黙って無視しない）。"""
    if not isinstance(answers, dict):
        raise ValueError("answers は {質問 id: 選択肢 id} の形にしてください")
    qs = question_by_id()
    errors = []
    for qid, cid in answers.items():
        if qid not in qs:
            errors.append(f"知らない質問 id: {qid!r}")
        elif not isinstance(cid, str) or cid not in choice_map(qs[qid]):
            ok = ", ".join(choice_map(qs[qid]))
            errors.append(f"{qid}: 知らない選択肢 {cid!r}（選べるのは: {ok}）")
    if errors:
        raise ValueError("回答ファイルに誤りがあります:\n  " + "\n  ".join(errors))
    return dict(answers)


@dataclass
class QuestionScore:
    id: str
    category: str
    state: str
    choice: str | None
    risk: int
    points: int
    max_points: int


@dataclass
class CategoryScore:
    id: str
    name: str
    score: int
    points: int
    max_points: int
    answered: int
    asked: int          # 尋ねる対象だった質問の数（親の答えで尋ねないものを除く）
    total: int


@dataclass
class ActionItem:
    id: str
    title: str
    why: str
    steps: list[str]
    effort: int
    risk: int
    ease: int
    priority: int
    severity: str
    questions: list[str] = field(default_factory=list)
    from_unknown: bool = False       # 「わからない」だけがきっかけ（まず現状の確認から）


@dataclass
class Assessment:
    answers: dict[str, str]
    questions: list[QuestionScore]
    categories: list[CategoryScore]
    actions: list[ActionItem]
    emergency: bool
    points: int
    max_points: int
    score: int
    answered: int
    unknown: int
    unanswered: int
    asked: int
    total: int


def _score(points: int, max_points: int) -> int:
    return round(100 * (1 - points / max_points)) if max_points else 100


def evaluate(answers: dict[str, str]) -> Assessment:
    answers = validate_answers(answers)
    qscores: list[QuestionScore] = []
    triggers: dict[str, list[tuple[int, str, bool]]] = {}     # action -> [(points, qid, is_unknown)]
    for q in Q.QUESTIONS:
        w, qid = q["weight"], q["id"]
        choice, risk = None, 0
        if not is_applicable(q, answers):
            if _parents_answered(q, answers):
                state = IMPLIED
                for parent in q["requires"]:
                    risk = max(risk, q.get("else_risk", {}).get(answers[parent], 0))
            else:
                state = UNANSWERED
        elif qid not in answers:
            state = UNANSWERED
        else:
            choice = answers[qid]
            c = choice_map(q)[choice]
            risk = c["risk"]
            state = UNKNOWN if choice == Q.UNKNOWN_ID else ANSWERED
            if risk > 0:
                for a in c["actions"]:
                    triggers.setdefault(a, []).append((w * risk, qid, state == UNKNOWN))
        qscores.append(QuestionScore(qid, q["category"], state, choice, risk, w * risk, w * MAX_RISK))

    categories = []
    for cid, name in Q.CATEGORIES.items():
        rows = [s for s in qscores if s.category == cid]
        pts, mx = sum(s.points for s in rows), sum(s.max_points for s in rows)
        categories.append(CategoryScore(
            cid, name, _score(pts, mx), pts, mx,
            answered=sum(s.state in (ANSWERED, UNKNOWN) for s in rows),
            asked=sum(s.state != IMPLIED for s in rows), total=len(rows)))

    actions = []
    for aid, trig in triggers.items():
        a = Q.ACTIONS[aid]
        risk = max(p for p, _, _ in trig)
        ease = 4 - a["effort"]
        actions.append(ActionItem(
            id=aid, title=a["title"], why=a["why"], steps=list(a["steps"]), effort=a["effort"],
            risk=risk, ease=ease, priority=risk * ease, severity=_severity(risk),
            questions=[qid for _, qid, _ in trig], from_unknown=all(u for _, _, u in trig)))
    actions.sort(key=lambda x: (-x.priority, -x.risk, x.effort, x.id))

    pts, mx = sum(s.points for s in qscores), sum(s.max_points for s in qscores)
    return Assessment(
        answers=answers, questions=qscores, categories=categories, actions=actions,
        emergency=answers.get(Q.EMERGENCY_QUESTION) in Q.EMERGENCY_CHOICES,
        points=pts, max_points=mx, score=_score(pts, mx),
        answered=sum(s.state in (ANSWERED, UNKNOWN) for s in qscores),
        unknown=sum(s.state == UNKNOWN for s in qscores),
        unanswered=sum(s.state == UNANSWERED for s in qscores),
        asked=sum(s.state != IMPLIED for s in qscores), total=len(qscores))
