# 評価結果の一覧（自動生成）

`eval/scripts/summarize.py` が `eval/results/*.json` から作った表。数字は手で書いていない。
「確かめられた」は「試した入力では違いが見つからなかった」の意味で、同じ動作の証明ではない。
**SMOKE** の付いた行は事前登録の設定（eval/PROTOCOL.md）で測っていないので、結果として使わない。

## 指標 1: 動作が同じと確かめられた割合

| データ | 腕 | 言語 | 確かめられた / 全本数 | 差あり | ビルド失敗 | 未対応 | 比較 0 件 | V も H も差 0 | V ケース一致（全本数が分母） | H ケース一致（全本数が分母） | 予算 | 種 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | baseline | java | 9/12 (75.0%) | 3 | 0 | 0 | 0 | 9/12 | 33891/36049 (94.0%) | 11893/11921 (99.8%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-baseline-java.json |
| dev | baseline | python | 9/12 (75.0%) | 3 | 0 | 0 | 0 | 9/12 | 33185/36049 (92.1%) | 11821/11921 (99.2%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-baseline-python.json |
| dev | toride-rule | java | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36049/36049 (100.0%) | 11921/11921 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-toride-rule-java.json |
| dev | toride-rule | python | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36049/36049 (100.0%) | 11921/11921 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-toride-rule-python.json |
| heldout | baseline | java | 11/12 (91.7%) | 1 | 0 | 0 | 0 | 10/12 | 36047/36048 (100.0%) | 11936/11938 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-heldout-baseline-java.json |
| heldout | baseline | python | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36048/36048 (100.0%) | 11938/11938 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-heldout-baseline-python.json |
| heldout | toride-rule | java | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36048/36048 (100.0%) | 11938/11938 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-heldout-toride-rule-java.json |
| heldout | toride-rule | python | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36048/36048 (100.0%) | 11938/11938 (100.0%) | 1000 | 20261201 | 6d1ebb6634 | 2026-11-30 | m1-heldout-toride-rule-python.json |

- dev（予算 1000・種 20261201）: 腕・言語のあいだでスイート V は同一（ハッシュ一致）
- heldout（予算 1000・種 20261201）: 腕・言語のあいだでスイート V は同一（ハッシュ一致）

### 確かめられなかったプログラム: dev / baseline / java

| プログラム | 状態 | 内容 |
|---|---|---|
| DATECHK | different | 711/3003 件で差; stdout:711 |
| INVUPD | different | 257/3004 件で差; stdout:257 |
| LOANAMT | different | 1190/3005 件で差; stdout:1190 |

### 確かめられなかったプログラム: dev / baseline / python

| プログラム | 状態 | 内容 |
|---|---|---|
| LOANAMT | different | 1194/3005 件で差; stdout:1194 |
| PRICETBL | different | 834/3003 件で差; stdout:834 |
| SALESRPT | different | 836/3005 件で差; stdout:836 |

### 確かめられなかったプログラム: heldout / baseline / java

| プログラム | 状態 | 内容 |
|---|---|---|
| TAXWHLD | different | 1/3004 件で差; stdout:1 |

V の COBOL 行カバレッジ（m1-dev-baseline-java.json、12 本）: 最小 95.29% / 平均 99.61% / 最大 100.0%

## 指標 1（副次）: 第三者のプログラム（GnuCOBOL 3.1.2 のテスト）

| 範囲 | 言語 | 本数 | 変換・ビルドできた | 出力が cobc と一致 | 期待出力と一致 | 未対応 | 構文エラー | ビルド失敗 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 全部 | java | 253 | 70/253 (27.7%) | 68/253 (26.9%) | 68/253 (26.9%) | 160 | 19 | 4 | 0d660b612c+dirty | 2026-11-30 | public-java.json |
| in_subset_guess | java | 76 | 58/76 (76.3%) | 57/76 (75.0%) | 57/76 (75.0%) | 12 | 6 | 0 | 0d660b612c+dirty | 2026-11-30 | public-java.json |
| 全部 | python | 253 | 76/253 (30.0%) | 75/253 (29.6%) | 75/253 (29.6%) | 158 | 19 | 0 | 0d660b612c+dirty | 2026-11-30 | public-python.json |
| in_subset_guess | python | 76 | 60/76 (78.9%) | 60/76 (78.9%) | 60/76 (78.9%) | 10 | 6 | 0 | 0d660b612c+dirty | 2026-11-30 | public-python.json |

未対応の理由 上位（public-java.json）: SPECIAL-NAMES paragraph entries ×11、USAGE COMP-5 ×10、more than 18 digits in 'S9V9(35)' ×10、ROUNDED MODE ×9、Z"..." literal ×7、USAGE BINARY-LONG ×6、compiler directive ×6、USAGE BINARY-CHAR ×5、FUNCTION EXCEPTION-STATUS ×4、USAGE COMP-6 ×4

未対応の理由 上位（public-python.json）: SPECIAL-NAMES paragraph entries ×11、USAGE COMP-5 ×10、more than 18 digits in 'S9V9(35)' ×10、ROUNDED MODE ×9、Z"..." literal ×7、USAGE BINARY-LONG ×6、compiler directive ×6、USAGE BINARY-CHAR ×5、FUNCTION EXCEPTION-STATUS ×4、USAGE COMP-6 ×4

## 指標 2: 仕込んだ違いの検出率

（結果ファイルなし）

## 指標 3: 脆弱性を持ち込まない（SAST 差分、重大度 low 以上）

| データ | 腕 | 言語 | 検査できた / 全本数 | 持ち込み（プログラムごとのコード） | CWE | 引き継ぎ | 解消 | 持ち込み（実行時ライブラリ、別枠） | 動いた検査 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | baseline | java | 12/12 | 0 | - | 0 | 0 | - | semgrep: ran 12; toride-java: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-dev-baseline-java.json |
| dev | baseline | python | 12/12 | 0 | - | 0 | 0 | - | bandit: ran 12; semgrep: ran 12; toride-python: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-dev-baseline-python.json |
| dev | toride-rule | java | 12/12 | 0 | - | 0 | 0 | 0 | semgrep: ran 12; toride-java: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-dev-toride-rule-java.json |
| dev | toride-rule | python | 12/12 | 0 | - | 0 | 0 | 0 | bandit: ran 12; semgrep: ran 12; toride-python: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-dev-toride-rule-python.json |
| heldout | baseline | java | 12/12 | 0 | - | 0 | 0 | - | semgrep: ran 12; toride-java: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-heldout-baseline-java.json |
| heldout | baseline | python | 12/12 | 0 | - | 0 | 0 | - | bandit: ran 12; semgrep: ran 12; toride-python: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-heldout-baseline-python.json |
| heldout | toride-rule | java | 12/12 | 0 | - | 0 | 0 | 0 | semgrep: ran 12; toride-java: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-heldout-toride-rule-java.json |
| heldout | toride-rule | python | 12/12 | 0 | - | 0 | 0 | 0 | bandit: ran 12; semgrep: ran 12; toride-python: ran 12 | 0d660b612c+dirty | 2026-11-30 | m3-heldout-toride-rule-python.json |

0 件の意味は「動いた検査ツールの既知パターンの範囲で 0 件」まで。移行できなかったプログラムは 0 件に数えていない。

## 測っていないもの

- 指標 1: dev / toride-loop / python（探索的・任意）
- 指標 1: dev / toride-loop / java（探索的・任意）
- 指標 2: dev
- 指標 1: heldout / toride-loop / python（探索的・任意）
- 指標 1: heldout / toride-loop / java（探索的・任意）
- 指標 2: heldout
- 指標 4（1 コマンド）: この一覧のスクリプトでは測らない（`toride migrate` を別に実行して記録する）
- NIST COBOL-85: 取得できず未使用（eval/PROTOCOL.md）
