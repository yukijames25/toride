# 評価結果の一覧（自動生成）

`eval/scripts/summarize.py` が `eval/results/*.json` から作った表。数字は手で書いていない。
「確かめられた」は「試した入力では違いが見つからなかった」の意味で、同じ動作の証明ではない。
**SMOKE** の付いた行は事前登録の設定（eval/PROTOCOL.md）で測っていないので、結果として使わない。

## 指標 1: 動作が同じと確かめられた割合

| データ | 腕 | 言語 | 確かめられた / 全本数 | 差あり | ビルド失敗 | 未対応 | 比較 0 件 | V も H も差 0 | V ケース一致（全本数が分母） | H ケース一致（全本数が分母） | 予算 | 種 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev **SMOKE** | baseline | java | 3/3 (100.0%) | 0 | 0 | 0 | 0 | 3/3 | 464/464 (100.0%) | 149/149 (100.0%) | 50 | 20261201 | 1d555f2987+dirty | 2026-11-30 | m1-dev-baseline-java.json |
| dev **SMOKE** | baseline | python | 3/3 (100.0%) | 0 | 0 | 0 | 0 | 3/3 | 464/464 (100.0%) | 149/149 (100.0%) | 50 | 20261201 | 1d555f2987+dirty | 2026-11-30 | m1-dev-baseline-python.json |
| dev **SMOKE** | toride-rule | java | 3/3 (100.0%) | 0 | 0 | 0 | 0 | 3/3 | 464/464 (100.0%) | 149/149 (100.0%) | 50 | 20261201 | 1d555f2987+dirty | 2026-11-30 | m1-dev-toride-rule-java.json |
| dev **SMOKE** | toride-rule | python | 3/3 (100.0%) | 0 | 0 | 0 | 0 | 3/3 | 464/464 (100.0%) | 149/149 (100.0%) | 50 | 20261201 | 1d555f2987+dirty | 2026-11-30 | m1-dev-toride-rule-python.json |

- dev（予算 50・種 20261201）: 腕・言語のあいだでスイート V は同一（ハッシュ一致）

V の COBOL 行カバレッジ（m1-dev-baseline-java.json、3 本）: 最小 98.02% / 平均 99.34% / 最大 100.0%

## 指標 1（副次）: 第三者のプログラム（GnuCOBOL 3.1.2 のテスト）

| 範囲 | 言語 | 本数 | 変換・ビルドできた | 出力が cobc と一致 | 期待出力と一致 | 未対応 | 構文エラー | ビルド失敗 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 全部 **SMOKE** | java | 30 | 6/30 (20.0%) | 6/30 (20.0%) | 6/30 (20.0%) | 19 | 4 | 1 | 1d555f2987+dirty | 2026-11-30 | public-java.json |
| in_subset_guess **SMOKE** | java | 8 | 6/8 (75.0%) | 6/8 (75.0%) | 6/8 (75.0%) | 1 | 1 | 0 | 1d555f2987+dirty | 2026-11-30 | public-java.json |
| 全部 **SMOKE** | python | 30 | 7/30 (23.3%) | 7/30 (23.3%) | 7/30 (23.3%) | 19 | 4 | 0 | 1d555f2987+dirty | 2026-11-30 | public-python.json |
| in_subset_guess **SMOKE** | python | 8 | 6/8 (75.0%) | 6/8 (75.0%) | 6/8 (75.0%) | 1 | 1 | 0 | 1d555f2987+dirty | 2026-11-30 | public-python.json |

未対応の理由 上位（public-java.json **SMOKE**）: USAGE COMP-6 ×4、level 78 constant ×3、ORGANIZATION SEQUENTIAL (only LINE SEQUENTIAL) (Java back end) ×2、USAGE POINTER ×2、compiler directive ×2、EXHIBIT statement ×1、OPEN I-O ×1、USAGE BINARY-CHAR ×1、USAGE BINARY-DOUBLE ×1、USAGE COMP-5 ×1

未対応の理由 上位（public-python.json **SMOKE**）: USAGE COMP-6 ×4、level 78 constant ×3、USAGE POINTER ×2、compiler directive ×2、file organization SEQUENTIAL (only LINE SEQUENTIAL) ×2、EXHIBIT statement ×1、OPEN I-O ×1、USAGE BINARY-CHAR ×1、USAGE BINARY-DOUBLE ×1、USAGE COMP-5 ×1

## 指標 2: 仕込んだ違いの検出率

### dev **SMOKE** — m2-dev.json（commit f677050d17+dirty、選択の種 20261201、入力の種 [20261201, 1]、k=8、2026-11-30）

対象 2 本（指標 1 の入力: eval/results/smoke/m1-dev-toride-rule-python.json、確かめられた 3/3）。列挙 299、選択 16、stillborn 0（分母から除外）、分母 16。どれかで検出: 12/16 (75.0%)

| 入力の作り方 | 予算 20 | 予算 50 |
|---|---|---|
| samples | 12/16 (75.0%) | 12/16 (75.0%) |
| random | 2/16 (12.5%) | 3/16 (18.8%) |
| boundary | 5/16 (31.2%) | 8/16 (50.0%) |
| coverage | 12/16 (75.0%) | 12/16 (75.0%) |
| combined | 12/16 (75.0%) | 12/16 (75.0%) |

| 演算子 | 選択 | stillborn | どれかで検出 | samples@50 | random@50 | boundary@50 | coverage@50 | combined@50 |
|---|---|---|---|---|---|---|---|---|
| ARITH-ORDER | 2 | 0 | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) | 1/2 (50.0%) | 2/2 (100.0%) | 2/2 (100.0%) |
| CONST-NUDGE | 2 | 0 | 2/2 (100.0%) | 2/2 (100.0%) | 1/2 (50.0%) | 2/2 (100.0%) | 2/2 (100.0%) | 2/2 (100.0%) |
| JUST-FLIP | 2 | 0 | 1/2 (50.0%) | 1/2 (50.0%) | 1/2 (50.0%) | 1/2 (50.0%) | 1/2 (50.0%) | 1/2 (50.0%) |
| PIC-WIDEN | 1 | 0 | 0/1 (0.0%) | 0/1 (0.0%) | 0/1 (0.0%) | 0/1 (0.0%) | 0/1 (0.0%) | 0/1 (0.0%) |
| REFMOD-SHIFT | 1 | 0 | 1/1 (100.0%) | 1/1 (100.0%) | 1/1 (100.0%) | 1/1 (100.0%) | 1/1 (100.0%) | 1/1 (100.0%) |
| ROUND-ADD | 2 | 0 | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) | 1/2 (50.0%) | 2/2 (100.0%) | 2/2 (100.0%) |
| SIGN-DROP | 2 | 0 | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) | 2/2 (100.0%) | 2/2 (100.0%) | 2/2 (100.0%) |
| SIZEERR-ADD | 2 | 0 | 0/2 (0.0%) | 0/2 (0.0%) | 0/2 (0.0%) | 0/2 (0.0%) | 0/2 (0.0%) | 0/2 (0.0%) |
| SIZEERR-DROP | 2 | 0 | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) | 0/2 (0.0%) | 2/2 (100.0%) | 2/2 (100.0%) |

種を変えたときの幅（検出数 最小–最大 / 分母、平均の割合）:

| 入力の作り方 | 予算 20 | 予算 50 |
|---|---|---|
| samples | 12–12/16（平均 75.0%） | 12–12/16（平均 75.0%） |
| random | 2–2/16（平均 12.5%） | 3–4/16（平均 21.9%） |
| boundary | 5–5/16（平均 31.2%） | 8–8/16（平均 50.0%） |
| coverage | 12–12/16（平均 75.0%） | 12–12/16（平均 75.0%） |
| combined | 12–12/16（平均 75.0%） | 12–12/16（平均 75.0%） |

どの方法でも未検出: 4 個（分母に残す。等価 mutant かどうかは別に手で調べる）

| プログラム | mutant | 演算子 | 行 | 内容 |
|---|---|---|---|---|
| INVOICE | SIZEERR-ADD@L214#0 | SIZEERR-ADD | 214 | COMPUTE WS-TAX-DIFF: overflow leaves the target unchanged |
| INVOICE | PIC-WIDEN@L69#0 | PIC-WIDEN | 69 | WS-TAX-DUE: PIC 9(9) -> 9(10) (one more integer digit) |
| PAYROLL | SIZEERR-ADD@L76#0 | SIZEERR-ADD | 76 | ADD WS-ERR-COUNT: overflow leaves the target unchanged |
| PAYROLL | JUST-FLIP@L26#0 | JUST-FLIP | 26 | IN-DEP-X: JUSTIFIED RIGHT added |

## 指標 3: 脆弱性を持ち込まない（SAST 差分、重大度 low 以上）

| データ | 腕 | 言語 | 検査できた / 全本数 | 持ち込み（プログラムごとのコード） | CWE | 引き継ぎ | 解消 | 持ち込み（実行時ライブラリ、別枠） | 動いた検査 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev **SMOKE** | baseline | java | 3/3 | 0 | - | 0 | 0 | - | semgrep: ran 3; toride-java: ran 3 | 1d555f2987+dirty | 2026-11-30 | m3-dev-baseline-java.json |
| dev **SMOKE** | baseline | python | 3/3 | 0 | - | 0 | 0 | - | bandit: ran 3; semgrep: ran 3; toride-python: ran 3 | 1d555f2987+dirty | 2026-11-30 | m3-dev-baseline-python.json |
| dev **SMOKE** | toride-rule | java | 3/3 | 0 | - | 0 | 0 | 0 | semgrep: ran 3; toride-java: ran 3 | 1d555f2987+dirty | 2026-11-30 | m3-dev-toride-rule-java.json |
| dev **SMOKE** | toride-rule | python | 3/3 | 0 | - | 0 | 0 | 0 | bandit: ran 3; semgrep: ran 3; toride-python: ran 3 | 1d555f2987+dirty | 2026-11-30 | m3-dev-toride-rule-python.json |

0 件の意味は「動いた検査ツールの既知パターンの範囲で 0 件」まで。移行できなかったプログラムは 0 件に数えていない。

## 測っていないもの

- 指標 1: dev / baseline / python
- 指標 3: dev / baseline / python
- 指標 1: dev / baseline / java
- 指標 3: dev / baseline / java
- 指標 1: dev / toride-rule / python
- 指標 3: dev / toride-rule / python
- 指標 1: dev / toride-rule / java
- 指標 3: dev / toride-rule / java
- 指標 1: dev / toride-loop / python（探索的・任意）
- 指標 1: dev / toride-loop / java（探索的・任意）
- 指標 2: dev
- 指標 1: heldout / baseline / python
- 指標 3: heldout / baseline / python
- 指標 1: heldout / baseline / java
- 指標 3: heldout / baseline / java
- 指標 1: heldout / toride-rule / python
- 指標 3: heldout / toride-rule / python
- 指標 1: heldout / toride-rule / java
- 指標 3: heldout / toride-rule / java
- 指標 1: heldout / toride-loop / python（探索的・任意）
- 指標 1: heldout / toride-loop / java（探索的・任意）
- 指標 2: heldout
- 指標 1（副次）: gnucobol 253 本 / python
- 指標 1（副次）: gnucobol 253 本 / java
- 指標 4（1 コマンド）: この一覧のスクリプトでは測らない（`toride migrate` を別に実行して記録する）
- NIST COBOL-85: 取得できず未使用（eval/PROTOCOL.md）
- 事前登録の設定でない実行（SMOKE、上の「測っていない」の判定には使っていない）: m1-dev-baseline-java.json, m1-dev-baseline-python.json, m1-dev-toride-rule-java.json, m1-dev-toride-rule-python.json, m2-dev.json, m3-dev-baseline-java.json, m3-dev-baseline-python.json, m3-dev-toride-rule-java.json, m3-dev-toride-rule-python.json, public-java.json, public-python.json
