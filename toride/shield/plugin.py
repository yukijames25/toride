"""A: 個人のセキュリティ点検（質問票）。完全オフライン。

- ネットワークは一切使わない（tests/shield/test_no_network.py が確かめる）。
- 実際のパスワード・メールアドレスなどは尋ねない。習慣と設定を、選択肢で答えるだけ。
- 結果はこの端末のファイルにだけ書く。回答・行動計画は 0600（本人だけが読める）で書く。

使い方:
    toride shield                         端末で対話形式
    toride shield --answers answers.json  回答ファイルから（対話なし）
    toride shield --example answers.json  回答ファイルの例を書く
"""
from __future__ import annotations

import json
import os
import sys
from typing import Callable

from toride.core.result import Finding, PluginResult, Table
from toride.shield import questions as Q
from toride.shield import scoring as S

NAME = "shield"
HELP = "A: 個人のセキュリティ点検（質問票・完全オフライン・何も送信しない）"

PRIVACY_NOTICE = "この点検はこの端末の中だけで動きます。回答も結果も、どこにも送信されません。"
DISCLAIMER = ("スコアは自己申告にもとづく目安で、安全の保証ではありません。"
              "実際に情報が漏れているかどうかを調べる機能（漏洩照会）はありません。")
SEVERITY_JA = {"high": "高", "medium": "中", "low": "低", "info": "参考"}
ANSWERS_FILE = "shield-answers.json"
PLAN_FILE = "shield-plan.md"


def add_arguments(parser) -> None:
    parser.add_argument("--answers", metavar="FILE", help="回答ファイル（JSON）から点検する（対話なし）")
    parser.add_argument("--example", metavar="FILE", help="回答ファイルの例を FILE に書いて終了する")
    parser.add_argument("--quiet", action="store_true", help="端末に結果の詳細を表示しない")


# --------------------------------------------------------------------------- ファイル
def write_private(path: str, text: str) -> None:
    """本人だけが読める権限（0600）で書く。既存ファイルの権限も 0600 に直す。"""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        os.chmod(path, 0o600)
    except OSError:          # 権限の概念がないファイルシステム
        pass


def example_answers() -> dict:
    """回答ファイルの例。各質問の 2 番目の選択肢を選んだ「よくある状態」（決定的）。"""
    answers: dict[str, str] = {}
    guide: dict[str, dict] = {}
    for q in Q.QUESTIONS:
        guide[q["id"]] = {
            "category": Q.CATEGORIES[q["category"]],
            "question": q["text"],
            "choices": {c["id"]: c["label"] for c in S.choices_for(q)},
        }
        if "requires" in q:
            guide[q["id"]]["asked_only_if"] = q["requires"]
        if S.is_applicable(q, answers):
            answers[q["id"]] = q["choices"][min(1, len(q["choices"]) - 1)]["id"]
    return {
        "_readme": [
            "toride shield の回答ファイルです。answers の値を、_guide にある選択肢の id に書き換えてください。",
            "わからない質問は \"unknown\" と書けます。書かなかった質問は「未回答」として扱われます。",
            "パスワード・メールアドレスなどの実際の値は、どこにも書かないでください（尋ねていません）。",
            "このファイルにはあなたの弱点が書かれます。他人に渡さないでください（0600 で保存されます）。",
        ],
        "answers": answers,
        "_guide": guide,
    }


def load_answers(path: str) -> dict[str, str]:
    with open(path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: JSON として読めません（{exc}）") from exc
    if isinstance(data, dict) and "answers" in data:
        data = data["answers"]
    return S.validate_answers(data)


# --------------------------------------------------------------------------- 対話
def interview(inp: Callable[[str], str] = input, out: Callable[[str], None] = print) -> tuple[dict[str, str], bool]:
    """端末で質問する。戻り値は (回答, 途中でやめたか)。"""
    out("")
    out("toride shield — 個人のセキュリティ点検")
    out(PRIVACY_NOTICE)
    out("パスワードやメールアドレスそのものは尋ねません。入力もしないでください。")
    out("番号で答えてください。 b = 1 つ戻る ／ q = ここでやめて、答えた分だけで結果を見る")
    answers: dict[str, str] = {}
    history: list[int] = []
    total = len(Q.QUESTIONS)
    i = 0
    last_cat = None
    while i < total:
        q = Q.QUESTIONS[i]
        if not S.is_applicable(q, answers):
            answers.pop(q["id"], None)
            i += 1
            continue
        if q["category"] != last_cat:
            last_cat = q["category"]
            out("")
            out(f"━━ {Q.CATEGORIES[last_cat]} ━━")
        choices = S.choices_for(q)
        out("")
        out(f"[{i + 1}/{total}] {q['text']}")
        out(f"      （{q['help']}）")
        for n, c in enumerate(choices, 1):
            out(f"  {n}. {c['label']}")
        while True:
            try:
                raw = inp(f"番号 (1-{len(choices)}, b, q) > ").strip().lower()
            except EOFError:
                raw = "q"
            if raw in ("q", "quit", "exit", "ｑ"):
                return answers, True
            if raw in ("b", "back", "ｂ"):
                if history:
                    i = history.pop()
                    answers.pop(Q.QUESTIONS[i]["id"], None)
                    last_cat = None
                    break
                out("  これが最初の質問です。")
                continue
            # 全角数字も受け付ける
            raw = raw.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
            if raw.isdigit() and 1 <= int(raw) <= len(choices):
                answers[q["id"]] = choices[int(raw) - 1]["id"]
                history.append(i)
                i += 1
                break
            out(f"  1 から {len(choices)} の番号、b、q のどれかを入力してください。")
    return answers, False


# --------------------------------------------------------------------------- 結果
def _steps_text(steps: list[str]) -> str:
    return "\n".join(f"{n}. {s}" for n, s in enumerate(steps, 1))


def build_result(a: S.Assessment, target: str = "質問票", quit_early: bool = False) -> PluginResult:
    qs = S.question_by_id()
    findings: list[Finding] = []
    tables: list[Table] = []

    if a.emergency:
        for n, step in enumerate(Q.EMERGENCY_STEPS, 1):
            findings.append(Finding(
                id=f"SHIELD-EMERG-{n:02d}", severity="high",
                title=f"【最初の 24 時間 {n}/{len(Q.EMERGENCY_STEPS)}】{step['title']}",
                detail=step["detail"], fix=_steps_text(step["steps"]),
                location=f"質問: {Q.EMERGENCY_QUESTION}"))
        tables.append(Table(
            title="最初の 24 時間チェックリスト（上から順に）",
            columns=["順番", "やること"],
            rows=[[n, s["title"]] for n, s in enumerate(Q.EMERGENCY_STEPS, 1)],
            note=Q.EMERGENCY_NOTE))

    for rank, act in enumerate(a.actions, 1):
        reasons = []
        for qid in act.questions:
            label = S.choice_map(qs[qid])[a.answers[qid]]["label"]
            reasons.append(f"・{qs[qid]['text']} → あなたの回答: {label}")
        detail = act.why
        if act.from_unknown:
            detail += "\n（「わからない」と答えた項目です。まず現在の状態を確認するところから始めてください。）"
        detail += (f"\n手間の目安: {Q.EFFORT_LABELS[act.effort]} ／ 優先度 {act.priority}"
                   f"（リスク {act.risk} × 手軽さ {act.ease}）／ 優先順位 {rank} 位"
                   "\nきっかけになった回答:\n" + "\n".join(reasons))
        findings.append(Finding(
            id=f"SHIELD-{act.id}", severity=act.severity, title=act.title, detail=detail,
            fix=_steps_text(act.steps), location="質問: " + ", ".join(act.questions)))

    tables.append(Table(
        title="カテゴリ別スコア",
        columns=["カテゴリ", "スコア（100 点満点）", "リスク点", "最大点", "回答した質問", "尋ねる対象の質問"],
        rows=[[c.name, c.score, c.points, c.max_points, c.answered, c.asked] for c in a.categories],
        note="スコア = 100 × (1 − リスク点 ÷ 最大点)。リスク点 = 質問の重み(1〜3) × 回答のリスク(0〜3)。"
             "未回答と「該当しない」は 0 点として数えています。"))
    if a.actions:
        tables.append(Table(
            title="やることリスト（優先度の高い順）",
            columns=["順位", "やること", "重要度", "手間の目安", "優先度", "リスク", "手軽さ"],
            rows=[[n, x.title, SEVERITY_JA[x.severity], Q.EFFORT_LABELS[x.effort], x.priority, x.risk, x.ease]
                  for n, x in enumerate(a.actions, 1)],
            note="優先度 = リスク（1〜9）× 手軽さ（約 5 分 = 3、約 15〜30 分 = 2、1 時間以上 = 1）。"
                 "「危険が大きく、すぐ終わるもの」が上に来ます。"))

    by_sev = {s: sum(x.severity == s for x in a.actions) for s in ("high", "medium", "low")}
    parts = []
    if a.emergency:
        parts.append("【緊急】漏洩の可能性があります。まず「最初の 24 時間チェックリスト」を上から順に行ってください。")
    parts.append(f"総合スコア {a.score}/100（回答 {a.answered}/{a.asked} 問）。")
    if a.actions:
        parts.append(f"やること {len(a.actions)} 件（重要度 高 {by_sev['high']}・中 {by_sev['medium']}・低 {by_sev['low']}）。")
    else:
        parts.append("回答の範囲では、追加でやることは見つかりませんでした。")
    if a.unanswered:
        parts.append(f"未回答が {a.unanswered} 問あるため、スコアは暫定です（未回答は安全として数えていますが、安全とは限りません）。")
    parts.append(DISCLAIMER)
    parts.append(PRIVACY_NOTICE)

    metrics = {
        "総合スコア": a.score, "リスク点": a.points, "最大点": a.max_points,
        "回答した質問": a.answered, "尋ねる対象の質問": a.asked, "質問の総数": a.total,
        "「わからない」の数": a.unknown, "未回答": a.unanswered, "途中で終了": quit_early,
        "緊急トラック": a.emergency,
        "やること（高）": by_sev["high"], "やること（中）": by_sev["medium"], "やること（低）": by_sev["low"],
        "外部への送信": "なし",
    }
    for c in a.categories:
        metrics[f"スコア: {c.name}"] = c.score

    return PluginResult(
        plugin=NAME, title="個人のセキュリティ点検（shield）", target=target,
        ok=not a.emergency and by_sev["high"] == 0 and a.unanswered == 0,
        summary=" ".join(parts), metrics=metrics, findings=findings, tables=tables)


def plan_markdown(a: S.Assessment) -> str:
    """印刷して使えるチェックリスト。"""
    lines = ["# セキュリティ行動計画（toride shield）", "",
             f"総合スコア: {a.score}/100（回答 {a.answered}/{a.asked} 問）", "",
             f"> {PRIVACY_NOTICE}", f"> {DISCLAIMER}", ""]
    if a.emergency:
        lines += ["## 最初の 24 時間チェックリスト（上から順に）", "", Q.EMERGENCY_NOTE, ""]
        for n, s in enumerate(Q.EMERGENCY_STEPS, 1):
            lines += [f"### {n}. {s['title']}", "", s["detail"], ""]
            lines += [f"- [ ] {t}" for t in s["steps"]] + [""]
    lines += ["## やることリスト（優先度の高い順）", ""]
    if not a.actions:
        lines += ["回答の範囲では、追加でやることは見つかりませんでした。", ""]
    for n, x in enumerate(a.actions, 1):
        lines += [f"### {n}. {x.title}", "",
                  f"重要度: {SEVERITY_JA[x.severity]} ／ 手間の目安: {Q.EFFORT_LABELS[x.effort]} ／ 優先度: {x.priority}", "",
                  x.why, ""]
        lines += [f"- [ ] {t}" for t in x.steps] + [""]
    lines += ["## カテゴリ別スコア", "", "| カテゴリ | スコア |", "|---|---|"]
    lines += [f"| {c.name} | {c.score} |" for c in a.categories]
    return "\n".join(lines) + "\n"


def terminal_report(a: S.Assessment, out: Callable[[str], None] = print, top: int = 5) -> None:
    out("")
    out("════════ 点検結果 ════════")
    if a.emergency:
        out("")
        out("【緊急】最初の 24 時間でやること（上から順に）")
        for n, s in enumerate(Q.EMERGENCY_STEPS, 1):
            out(f"  {n}. {s['title']}")
        out(f"  ※ {Q.EMERGENCY_NOTE}")
    out("")
    tail = f"・未回答 {a.unanswered} 問のため暫定" if a.unanswered else ""
    out(f"総合スコア: {a.score}/100（回答 {a.answered}/{a.asked} 問{tail}）")
    for c in a.categories:
        bar = "█" * (c.score // 10) + "░" * (10 - c.score // 10)
        out(f"  {bar} {c.score:3d}  {c.name}")
    if a.actions:
        out("")
        out(f"優先してやること（上位 {min(top, len(a.actions))} 件 / 全 {len(a.actions)} 件）")
        for n, x in enumerate(a.actions[:top], 1):
            out(f"  {n}. [{SEVERITY_JA[x.severity]}] {x.title}（{Q.EFFORT_LABELS[x.effort]}）")
    out("")
    out(DISCLAIMER)
    out(PRIVACY_NOTICE)


# --------------------------------------------------------------------------- 入口
def _is_fresh_dir(path: str) -> bool:
    try:
        return os.path.isdir(path) and not os.listdir(path)
    except OSError:
        return False


def run(args) -> PluginResult:
    out_dir = getattr(args, "out", None)
    quiet = getattr(args, "quiet", False)
    say = (lambda _s: None) if quiet else print

    example = getattr(args, "example", None)
    if example:
        write_private(example, json.dumps(example_answers(), ensure_ascii=False, indent=2) + "\n")
        print(f"回答ファイルの例を書きました: {example}（本人だけが読める権限 0600）")
        print(f"書き換えてから: toride shield --answers {example}")
        return PluginResult(
            plugin=NAME, title="個人のセキュリティ点検（shield）", target=example, ok=True,
            summary=f"回答ファイルの例を {example} に書きました（点検はまだ行っていません）。{PRIVACY_NOTICE}")

    # 結果には本人の弱点が書かれる。この後に作るファイル（結果 JSON・HTML を含む）を本人だけが読めるようにする。
    os.umask(0o077)
    if out_dir and _is_fresh_dir(out_dir):
        try:
            os.chmod(out_dir, 0o700)
        except OSError:
            pass

    answers_path = getattr(args, "answers", None)
    quit_early = False
    if answers_path:
        try:
            answers = load_answers(answers_path)
        except (OSError, ValueError) as exc:
            print(f"shield: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        target = f"回答ファイル: {os.path.basename(answers_path)}"
    else:
        answers, quit_early = interview()
        target = "質問票（対話）"

    a = S.evaluate(answers)
    result = build_result(a, target=target, quit_early=quit_early)

    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        write_private(os.path.join(out_dir, PLAN_FILE), plan_markdown(a))
        result.artifacts["行動計画（チェックリスト）"] = PLAN_FILE
        if not answers_path:
            doc = {"_readme": ["toride shield の回答です。あなたの弱点が書かれています。他人に渡さないでください。",
                               "同じ回答で再実行: toride shield --answers <このファイル>"],
                   "answers": a.answers}
            write_private(os.path.join(out_dir, ANSWERS_FILE), json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
            result.artifacts["回答（再実行用）"] = ANSWERS_FILE

    terminal_report(a, out=say)
    if out_dir:
        say("")
        say(f"手順つきの行動計画: {os.path.join(out_dir, PLAN_FILE)}")
        say("保存したファイルにはあなたの弱点が書かれています。本人だけが読める権限（0600）で保存しました。他人に渡さないでください。")
    return result
