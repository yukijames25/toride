#!/usr/bin/env python3
"""Render the result files as markdown tables (for RESULTS.md).

    python eval/scripts/summarize.py eval/results/*.json            # -> eval/results/SUMMARY.md
    python eval/scripts/summarize.py eval/results/*.json --out FILE

Every number is copied from the JSON files; nothing is typed by hand.  Each row
says which commit, seed and budget produced it.  Rows that were not run with
the pre-registered settings are marked SMOKE and must not be reported as results.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evallib as E  # noqa: E402

KINDS = ("metric1_equivalence", "metric1_public", "metric2_mutation", "metric3_sast")
LANGS = ("python", "java")


def frac(r: dict | None) -> str:
    if not r or r.get("d") is None:
        return "-"
    if not r["d"]:
        return f"{r['n']}/0"
    return f"{r['n']}/{r['d']} ({100.0 * r['n'] / r['d']:.1f}%)"


def prov(r: dict) -> str:
    g = r.get("git", {})
    c = (g.get("commit") or "unknown")[:10]
    if g.get("tracked_files_modified"):
        c += "+dirty"
    return c


def mark(r: dict) -> str:
    return "" if r.get("protocol_conformant") else " **SMOKE**"


def table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out + [""]


def load(paths: list[str]) -> list[dict]:
    out = []
    for p in sorted(paths):
        try:
            d = E.read_json(p)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(d, dict) and d.get("kind") in KINDS:
            d["_file"] = os.path.basename(p)
            out.append(d)
    return out


def render(results: list[dict]) -> str:
    L = ["# 評価結果の一覧（自動生成）", "",
         "`eval/scripts/summarize.py` が `eval/results/*.json` から作った表。数字は手で書いていない。",
         "「確かめられた」は「試した入力では違いが見つからなかった」の意味で、同じ動作の証明ではない。",
         "**SMOKE** の付いた行は事前登録の設定（eval/PROTOCOL.md）で測っていないので、結果として使わない。", ""]
    by = {k: [r for r in results if r["kind"] == k] for k in KINDS}

    L += ["## 指標 1: 動作が同じと確かめられた割合", ""]
    rows = []
    for r in by["metric1_equivalence"]:
        s = r["summary"]
        st = s["by_status"]
        rows.append([r["set"] + mark(r), r["arm"], r["lang"], frac(s["verified_rate"]),
                     st["different"], st["build-failed"], st["unsupported"], st["not-compared"],
                     f"{s['verified_and_h_no_difference']}/{s['programs']}",
                     frac(s["v_case_agreement_all_programs"]), frac(s["h_case_agreement_all_programs"]),
                     r["budget"], r["seed"], prov(r), r["date"][:10], r["_file"]])
    L += table(["データ", "腕", "言語", "確かめられた / 全本数", "差あり", "ビルド失敗", "未対応", "比較 0 件",
                "V も H も差 0", "V ケース一致（全本数が分母）", "H ケース一致（全本数が分母）",
                "予算", "種", "commit", "日付", "ファイル"], rows) if rows else ["（結果ファイルなし）", ""]
    # identical-suite check between arms
    groups: dict[tuple, dict[str, set]] = {}
    for r in by["metric1_equivalence"]:
        for p in r["programs"]:
            groups.setdefault((r["set"], r["budget"], r["seed"]), {}).setdefault(
                p["program"], set()).add(p["suite"]["v_sha256"])
    for key, progs in sorted(groups.items()):
        bad = sorted(n for n, hs in progs.items() if len(hs) > 1)
        L.append(f"- {key[0]}（予算 {key[1]}・種 {key[2]}）: 腕・言語のあいだでスイート V は"
                 + ("同一（ハッシュ一致）" if not bad else f" **不一致**: {', '.join(bad)}（比べてはいけない）"))
    L.append("")
    for r in by["metric1_equivalence"]:
        notv = [p for p in r["programs"] if p["status"] != "verified"]
        if not notv:
            continue
        L += [f"### 確かめられなかったプログラム: {r['set']} / {r['arm']} / {r['lang']}{mark(r)}", ""]
        rows = []
        for p in notv:
            why = p["candidate"].get("unsupported_feature") or p["candidate"].get("error") or ""
            if p["status"] == "different":
                why = f"{p['v']['different']}/{p['v']['compared']} 件で差; " + ", ".join(
                    f"{k}:{v}" for k, v in sorted(p["v"]["channels"].items()))
            rows.append([p["program"], p["status"], str(why).replace("|", "/").replace("\n", " ")[:160]])
        L += table(["プログラム", "状態", "内容"], rows)
    covs = [r for r in by["metric1_equivalence"]]
    if covs:
        r = covs[0]
        vals = [p["suite"]["v_cobol_line_coverage"]["line_percent"] for p in r["programs"]
                if p["suite"].get("v_cobol_line_coverage")
                and p["suite"]["v_cobol_line_coverage"]["line_percent"] is not None]
        if vals:
            L += [f"V の COBOL 行カバレッジ（{r['_file']}、{len(vals)} 本）: 最小 {min(vals)}% / "
                  f"平均 {sum(vals) / len(vals):.2f}% / 最大 {max(vals)}%", ""]

    L += ["## 指標 1（副次）: 第三者のプログラム（GnuCOBOL 3.1.2 のテスト）", ""]
    rows = []
    for r in by["metric1_public"]:
        for label, key in (("全部", "all"), ("in_subset_guess", "in_subset_guess")):
            s = r["summary"][key]
            c = s["by_class"]
            rows.append([label + mark(r), r["lang"], s["programs"], frac(s["translated_and_built"]),
                         frac(s["output_matches_cobc"]), frac(s["output_matches_expected"]),
                         c["unsupported"], c["parse-error"], c["build-failed"],
                         prov(r), r["date"][:10], r["_file"]])
    L += table(["範囲", "言語", "本数", "変換・ビルドできた", "出力が cobc と一致", "期待出力と一致",
                "未対応", "構文エラー", "ビルド失敗", "commit", "日付", "ファイル"], rows) if rows \
        else ["（結果ファイルなし）", ""]
    for r in by["metric1_public"]:
        h = r["summary"]["unsupported_feature_histogram"][:10]
        if h:
            L += [f"未対応の理由 上位（{r['_file']}{mark(r)}）: "
                  + "、".join(f"{x['feature']} ×{x['programs']}" for x in h), ""]

    L += ["## 指標 2: 仕込んだ違いの検出率", ""]
    if not by["metric2_mutation"]:
        L += ["（結果ファイルなし）", ""]
    for r in by["metric2_mutation"]:
        s = r["summary"]
        L += [f"### {r['set']}{mark(r)} — {r['_file']}（commit {prov(r)}、選択の種 {r['seed']}、"
              f"入力の種 {r['input_seeds']}、k={r['k']}、{r['date'][:10]}）", "",
              f"対象 {s['programs']} 本（指標 1 の入力: {r['metric1_input']['file']}、"
              f"確かめられた {len(r['metric1_input']['verified'])}/{r['metric1_input']['programs_total']}）。"
              f"列挙 {s['mutants_enumerated']}、選択 {s['mutants_selected']}、stillborn {s['stillborn']}（分母から除外）、"
              f"分母 {s['mutants_in_denominator']}。どれかで検出: {frac(s['detected_by_any_strategy'])}", ""]
        budgets = [str(b) for b in r["budgets"]]
        L += table(["入力の作り方"] + [f"予算 {b}" for b in budgets],
                   [[st] + [frac(s["per_strategy"][st][b]) for b in budgets] for st in s["per_strategy"]])
        top = budgets[-1]
        L += table(["演算子", "選択", "stillborn", "どれかで検出"] + [f"{st}@{top}" for st in s["per_strategy"]],
                   [[op, o["selected"], o["stillborn"], frac(o["detected_by_any_strategy"])]
                    + [frac(o["per_strategy"][st][top]) for st in s["per_strategy"]]
                    for op, o in s["per_operator"].items()])
        if "spread_over_seeds" in s:
            L += ["種を変えたときの幅（検出数 最小–最大 / 分母、平均の割合）:", ""]
            L += table(["入力の作り方"] + [f"予算 {b}" for b in budgets],
                       [[st] + [f"{v[b]['min']}–{v[b]['max']}/{v[b]['d']}（平均 "
                                + ("-" if v[b]['mean_rate'] is None else f"{100 * v[b]['mean_rate']:.1f}%") + "）"
                                for b in budgets] for st, v in s["spread_over_seeds"].items()])
        und = s["undetected_by_everything"]
        L += [f"どの方法でも未検出: {len(und)} 個（分母に残す。等価 mutant かどうかは別に手で調べる）", ""]
        if und:
            L += table(["プログラム", "mutant", "演算子", "行", "内容"],
                       [[u["program"], u["id"], u["operator"], u["line"],
                         str(u["description"]).replace("|", "/")] for u in und])

    L += ["## 指標 3: 脆弱性を持ち込まない（SAST 差分、重大度 low 以上）", ""]
    rows = []
    for r in by["metric3_sast"]:
        s = r["summary"]
        tools = "; ".join(f"{t}: " + ",".join(f"{k} {v}" for k, v in sorted(d.items()))
                          for t, d in sorted(s["after_tool_statuses"].items()))
        rows.append([r["set"] + mark(r), r["arm"], r["lang"], f"{s['scanned']}/{s['programs']}",
                     s["generated_introduced_findings"],
                     ", ".join(s["generated_introduced_cwes"]) or "-",
                     s["generated_carried_over_findings"], s["generated_removed_findings"],
                     s["runtime_library_introduced_distinct_findings"] if s["runtime_library_scanned_with"] else "-",
                     tools, prov(r), r["date"][:10], r["_file"]])
    L += table(["データ", "腕", "言語", "検査できた / 全本数", "持ち込み（プログラムごとのコード）", "CWE",
                "引き継ぎ", "解消", "持ち込み（実行時ライブラリ、別枠）", "動いた検査", "commit", "日付", "ファイル"],
               rows) if rows else ["（結果ファイルなし）", ""]
    L += ["0 件の意味は「動いた検査ツールの既知パターンの範囲で 0 件」まで。移行できなかったプログラムは 0 件に数えていない。", ""]

    L += ["## 測っていないもの", ""]
    missing = []
    have1 = {(r["set"], r["arm"], r["lang"]) for r in by["metric1_equivalence"] if r.get("protocol_conformant")}
    have3 = {(r["set"], r["arm"], r["lang"]) for r in by["metric3_sast"] if r.get("protocol_conformant")}
    for st in E.SETS:
        for arm in ("baseline", "toride-rule", "toride-loop"):
            for lang in LANGS:
                tag = "（探索的・任意）" if arm == "toride-loop" else ""
                if arm == "toride-loop":
                    got = any(k[0] == st and k[2] == lang and k[1] not in E.ARMS for k in have1)
                else:
                    got = (st, arm, lang) in have1
                if not got:
                    missing.append(f"指標 1: {st} / {arm} / {lang}{tag}")
                if arm != "toride-loop" and (st, arm, lang) not in have3:
                    missing.append(f"指標 3: {st} / {arm} / {lang}")
        m2 = [r for r in by["metric2_mutation"] if r["set"] == st and r.get("protocol_conformant")]
        if not m2:
            missing.append(f"指標 2: {st}")
        elif not any("spread_over_seeds" in r["summary"] for r in m2):
            missing.append(f"指標 2: {st} の種を変えた 3 回（任意）")
    for lang in LANGS:
        if not any(r["lang"] == lang and r.get("protocol_conformant") for r in by["metric1_public"]):
            missing.append(f"指標 1（副次）: gnucobol 253 本 / {lang}")
    missing.append("指標 4（1 コマンド）: この一覧のスクリプトでは測らない（`toride migrate` を別に実行して記録する）")
    missing.append("NIST COBOL-85: 取得できず未使用（eval/PROTOCOL.md）")
    smoke = [r["_file"] for r in results if not r.get("protocol_conformant")]
    if smoke:
        missing.append("事前登録の設定でない実行（SMOKE、上の「測っていない」の判定には使っていない）: " + ", ".join(smoke))
    L += [f"- {m}" for m in missing] + [""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default=os.path.join(E.RESULTS, "SUMMARY.md"))
    args = ap.parse_args(argv)
    results = load(args.files)
    text = render(results)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"{len(results)} result file(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
