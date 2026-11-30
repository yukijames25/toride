# 評価結果の一覧（自動生成）

`eval/scripts/summarize.py` が `eval/results/*.json` から作った表。数字は手で書いていない。
「確かめられた」は「試した入力では違いが見つからなかった」の意味で、同じ動作の証明ではない。
**SMOKE** の付いた行は事前登録の設定（eval/PROTOCOL.md）で測っていないので、結果として使わない。

## 指標 1: 動作が同じと確かめられた割合

| データ | 腕 | 言語 | 確かめられた / 全本数 | 差あり | ビルド失敗 | 未対応 | 比較 0 件 | V も H も差 0 | V ケース一致（全本数が分母） | H ケース一致（全本数が分母） | 予算 | 種 | commit | 日付 | ファイル |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | baseline | java | 9/12 (75.0%) | 3 | 0 | 0 | 0 | 9/12 | 33891/36049 (94.0%) | 11893/11921 (99.8%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-baseline-java.json |
| dev | baseline | python | 9/12 (75.0%) | 3 | 0 | 0 | 0 | 9/12 | 33185/36049 (92.1%) | 11821/11921 (99.2%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-baseline-python.json |
| dev | provided:dev | java | 11/12 (91.7%) | 1 | 0 | 0 | 0 | 11/12 | 35338/36049 (98.0%) | 11907/11921 (99.9%) | 1000 | 20261201 | 7773eb25da+dirty | 2026-11-30 | m1-dev-toride-loop-java.json |
| dev | provided:dev | python | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36049/36049 (100.0%) | 11921/11921 (100.0%) | 1000 | 20261201 | 7773eb25da+dirty | 2026-11-30 | m1-dev-toride-loop-python.json |
| dev | toride-rule | java | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36049/36049 (100.0%) | 11921/11921 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-toride-rule-java.json |
| dev | toride-rule | python | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36049/36049 (100.0%) | 11921/11921 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-dev-toride-rule-python.json |
| heldout | baseline | java | 11/12 (91.7%) | 1 | 0 | 0 | 0 | 10/12 | 36047/36048 (100.0%) | 11936/11938 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-heldout-baseline-java.json |
| heldout | baseline | python | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 12/12 | 36048/36048 (100.0%) | 11938/11938 (100.0%) | 1000 | 20261201 | 0d660b612c+dirty | 2026-11-30 | m1-heldout-baseline-python.json |
| heldout | provided:heldout | java | 12/12 (100.0%) | 0 | 0 | 0 | 0 | 11/12 | 36048/36048 (100.0%) | 11936/11938 (100.0%) | 1000 | 20261201 | 7773eb25da+dirty | 2026-11-30 | m1-heldout-toride-loop-java.json |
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

### 確かめられなかったプログラム: dev / provided:dev / java

| プログラム | 状態 | 内容 |
|---|---|---|
| DATECHK | different | 711/3003 件で差; stdout:711 |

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

### dev — m2-dev.json（commit 68b496035e+dirty、選択の種 20261201、入力の種 [20261201]、k=30、2026-11-30）

対象 12 本（指標 1 の入力: eval/results/m1-dev-toride-rule-python.json、確かめられた 12/12）。列挙 1533、選択 360、stillborn 0（分母から除外）、分母 360。どれかで検出: 267/360 (74.2%)

| 入力の作り方 | 予算 100 | 予算 300 | 予算 1000 |
|---|---|---|---|
| samples | 245/360 (68.1%) | 245/360 (68.1%) | 245/360 (68.1%) |
| random | 124/360 (34.4%) | 142/360 (39.4%) | 155/360 (43.1%) |
| boundary | 182/360 (50.6%) | 198/360 (55.0%) | 217/360 (60.3%) |
| coverage | 258/360 (71.7%) | 264/360 (73.3%) | 267/360 (74.2%) |
| combined | 254/360 (70.6%) | 259/360 (71.9%) | 265/360 (73.6%) |

| 演算子 | 選択 | stillborn | どれかで検出 | samples@1000 | random@1000 | boundary@1000 | coverage@1000 | combined@1000 |
|---|---|---|---|---|---|---|---|---|
| ALNUM-LEN | 16 | 0 | 9/16 (56.2%) | 6/16 (37.5%) | 5/16 (31.2%) | 7/16 (43.8%) | 9/16 (56.2%) | 9/16 (56.2%) |
| ARITH-ORDER | 15 | 0 | 15/15 (100.0%) | 15/15 (100.0%) | 8/15 (53.3%) | 12/15 (80.0%) | 15/15 (100.0%) | 15/15 (100.0%) |
| CONST-NUDGE | 25 | 0 | 25/25 (100.0%) | 23/25 (92.0%) | 12/25 (48.0%) | 19/25 (76.0%) | 25/25 (100.0%) | 25/25 (100.0%) |
| EDIT-PIC | 22 | 0 | 22/22 (100.0%) | 20/22 (90.9%) | 14/22 (63.6%) | 20/22 (90.9%) | 22/22 (100.0%) | 22/22 (100.0%) |
| INIT-VALUE | 21 | 0 | 21/21 (100.0%) | 21/21 (100.0%) | 20/21 (95.2%) | 21/21 (100.0%) | 21/21 (100.0%) | 21/21 (100.0%) |
| JUST-FLIP | 16 | 0 | 8/16 (50.0%) | 8/16 (50.0%) | 4/16 (25.0%) | 6/16 (37.5%) | 8/16 (50.0%) | 8/16 (50.0%) |
| LOOP-BOUND | 17 | 0 | 14/17 (82.4%) | 11/17 (64.7%) | 9/17 (52.9%) | 13/17 (76.5%) | 14/17 (82.4%) | 14/17 (82.4%) |
| MOVE-TRUNC | 6 | 0 | 6/6 (100.0%) | 5/6 (83.3%) | 3/6 (50.0%) | 2/6 (33.3%) | 6/6 (100.0%) | 6/6 (100.0%) |
| PIC-NARROW | 23 | 0 | 19/23 (82.6%) | 17/23 (73.9%) | 10/23 (43.5%) | 13/23 (56.5%) | 19/23 (82.6%) | 18/23 (78.3%) |
| PIC-SCALE | 24 | 0 | 15/24 (62.5%) | 15/24 (62.5%) | 8/24 (33.3%) | 14/24 (58.3%) | 15/24 (62.5%) | 15/24 (62.5%) |
| PIC-WIDEN | 24 | 0 | 9/24 (37.5%) | 9/24 (37.5%) | 6/24 (25.0%) | 8/24 (33.3%) | 9/24 (37.5%) | 9/24 (37.5%) |
| REFMOD-SHIFT | 14 | 0 | 14/14 (100.0%) | 13/14 (92.9%) | 10/14 (71.4%) | 10/14 (71.4%) | 14/14 (100.0%) | 14/14 (100.0%) |
| REL-BOUNDARY | 24 | 0 | 21/24 (87.5%) | 20/24 (83.3%) | 13/24 (54.2%) | 18/24 (75.0%) | 21/24 (87.5%) | 21/24 (87.5%) |
| ROUND-ADD | 15 | 0 | 13/15 (86.7%) | 11/15 (73.3%) | 6/15 (40.0%) | 10/15 (66.7%) | 13/15 (86.7%) | 13/15 (86.7%) |
| ROUND-DROP | 15 | 0 | 15/15 (100.0%) | 14/15 (93.3%) | 9/15 (60.0%) | 13/15 (86.7%) | 15/15 (100.0%) | 15/15 (100.0%) |
| SIGN-ADD | 22 | 0 | 9/22 (40.9%) | 9/22 (40.9%) | 8/22 (36.4%) | 9/22 (40.9%) | 9/22 (40.9%) | 9/22 (40.9%) |
| SIGN-DROP | 12 | 0 | 9/12 (75.0%) | 9/12 (75.0%) | 3/12 (25.0%) | 8/12 (66.7%) | 9/12 (75.0%) | 9/12 (75.0%) |
| SIZEERR-ADD | 24 | 0 | 0/24 (0.0%) | 0/24 (0.0%) | 0/24 (0.0%) | 0/24 (0.0%) | 0/24 (0.0%) | 0/24 (0.0%) |
| SIZEERR-DROP | 12 | 0 | 10/12 (83.3%) | 8/12 (66.7%) | 2/12 (16.7%) | 6/12 (50.0%) | 10/12 (83.3%) | 9/12 (75.0%) |
| STR-DELIM | 5 | 0 | 5/5 (100.0%) | 4/5 (80.0%) | 2/5 (40.0%) | 3/5 (60.0%) | 5/5 (100.0%) | 5/5 (100.0%) |
| THRU-BOUND | 8 | 0 | 8/8 (100.0%) | 7/8 (87.5%) | 3/8 (37.5%) | 5/8 (62.5%) | 8/8 (100.0%) | 8/8 (100.0%) |

どの方法でも未検出: 93 個（分母に残す。等価 mutant かどうかは別に手で調べる）

| プログラム | mutant | 演算子 | 行 | 内容 |
|---|---|---|---|---|
| ADDRFMT | LOOP-BOUND@L64#0 | LOOP-BOUND | 64 | PERFORM UNTIL: WITH TEST AFTER |
| ADDRFMT | SIZEERR-ADD@L128#0 | SIZEERR-ADD | 128 | ADD WS-REJECTS: overflow leaves the target unchanged |
| ADDRFMT | SIGN-ADD@L47#0 | SIGN-ADD | 47 | WS-UPTR: PIC 9(3) -> S9(3) (signed) |
| ADDRFMT | PIC-SCALE@L46#0 | PIC-SCALE | 46 | WS-DIGITS: PIC 99 -> 9(2)V9(1) (one more decimal place) |
| ADDRFMT | ALNUM-LEN@L43#0 | ALNUM-LEN | 43 | WS-CORP-CODE: length 2 -> 3 |
| ADDRFMT | SIZEERR-ADD@L176#0 | SIZEERR-ADD | 176 | ADD WS-LABELS: overflow leaves the target unchanged |
| BANKBAT | SIZEERR-ADD@L124#0 | SIZEERR-ADD | 124 | COMPUTE WS-INT: overflow leaves the target unchanged |
| BANKBAT | ALNUM-LEN@L31#0 | ALNUM-LEN | 31 | WS-EOF-SW: length 1 -> 2 |
| BANKBAT | SIZEERR-ADD@L148#0 | SIZEERR-ADD | 148 | ADD WS-OD-COUNT: overflow leaves the target unchanged |
| BANKBAT | PIC-SCALE@L37#1 | PIC-SCALE | 37 | WS-NSF-FEE: PIC 9V99 -> 9(1)V9(1) (one decimal place fewer) |
| BANKBAT | PIC-WIDEN@L35#0 | PIC-WIDEN | 35 | WS-TEST: PIC S9(8)V99 -> S9(9)V9(2) (one more integer digit) |
| CURRCONV | SIZEERR-ADD@L65#0 | SIZEERR-ADD | 65 | ADD WS-REQ-NO: overflow leaves the target unchanged |
| CURRCONV | SIGN-ADD@L50#0 | SIGN-ADD | 50 | WS-R3: PIC 9(9)V999 -> S9(9)V9(3) (signed) |
| CURRCONV | SIZEERR-DROP@L133#0 | SIZEERR-DROP | 133 | COMPUTE WS-R2: [NOT] ON SIZE ERROR removed (silent truncation) |
| CURRCONV | JUST-FLIP@L40#0 | JUST-FLIP | 40 | WS-OVF-SW: JUSTIFIED RIGHT added |
| CURRCONV | PIC-WIDEN@L51#0 | PIC-WIDEN | 51 | WS-FEE: PIC 9(7)V999 -> 9(8)V9(3) (one more integer digit) |
| CURRCONV | SIZEERR-ADD@L108#0 | SIZEERR-ADD | 108 | ADD WS-ERRORS: overflow leaves the target unchanged |
| CURRCONV | SIGN-ADD@L52#0 | SIGN-ADD | 52 | WS-CROSS: PIC 9(5)V9(6) -> S9(5)V9(6) (signed) |
| CURRCONV | PIC-WIDEN@L52#0 | PIC-WIDEN | 52 | WS-CROSS: PIC 9(5)V9(6) -> 9(6)V9(6) (one more integer digit) |
| DATECHK | SIZEERR-ADD@L137#0 | SIZEERR-ADD | 137 | ADD WS-MAX-DAY: overflow leaves the target unchanged |
| DATECHK | ROUND-ADD@L167#0 | ROUND-ADD | 167 | COMPUTE WS-DOW-IX: ROUNDED added |
| DATECHK | REL-BOUNDARY@L100#0 | REL-BOUNDARY | 100 | WHEN: > -> >= |
| DATECHK | PIC-WIDEN@L54#0 | PIC-WIDEN | 54 | WS-ABS-DIFF: PIC 9(6) -> 9(7) (one more integer digit) |
| DATECHK | PIC-SCALE@L41#0 | PIC-SCALE | 41 | WS-R100: PIC 9(3) -> 9(3)V9(1) (one more decimal place) |
| DATECHK | ALNUM-LEN@L30#0 | ALNUM-LEN | 30 | WS-EOF-SW: length 1 -> 2 |
| DATECHK | PIC-NARROW@L44#0 | PIC-NARROW | 44 | WS-L4: PIC 9(4) -> 9(3) (one integer digit fewer) |
| DATECHK | SIZEERR-ADD@L64#0 | SIZEERR-ADD | 64 | ADD WS-LINE-NO: overflow leaves the target unchanged |
| DATECHK | SIGN-ADD@L46#0 | SIGN-ADD | 46 | WS-L400: PIC 9(4) -> S9(4) (signed) |
| DATECHK | JUST-FLIP@L16#0 | JUST-FLIP | 16 | WS-DATE-X: JUSTIFIED RIGHT added |
| DATECHK | PIC-WIDEN@L41#0 | PIC-WIDEN | 41 | WS-R100: PIC 9(3) -> 9(4) (one more integer digit) |
| GRADES | SIZEERR-ADD@L148#0 | SIZEERR-ADD | 148 | DIVIDE WS-BAR-LEN: overflow leaves the target unchanged |
| GRADES | PIC-WIDEN@L42#0 | PIC-WIDEN | 42 | WS-PASS-PCT: PIC 9(3)V9 -> 9(4)V9(1) (one more integer digit) |
| GRADES | SIGN-ADD@L40#0 | SIGN-ADD | 40 | WS-MEDIAN: PIC 9(3)V9 -> S9(3)V9(1) (signed) |
| GRADES | SIZEERR-ADD@L85#0 | SIZEERR-ADD | 85 | ADD WS-ERRORS: overflow leaves the target unchanged |
| GRADES | ROUND-ADD@L167#0 | ROUND-ADD | 167 | COMPUTE WS-MEDIAN: ROUNDED added |
| GRADES | JUST-FLIP@L21#0 | JUST-FLIP | 21 | ST-NAME: JUSTIFIED RIGHT added |
| GRADES | PIC-SCALE@L40#0 | PIC-SCALE | 40 | WS-MEDIAN: PIC 9(3)V9 -> 9(3)V9(2) (one more decimal place) |
| GRADES | PIC-WIDEN@L30#0 | PIC-WIDEN | 30 | WS-I: PIC 99 -> 9(3) (one more integer digit) |
| INTEREST | SIZEERR-ADD@L139#0 | SIZEERR-ADD | 139 | SUBTRACT WS-P: overflow leaves the target unchanged |
| INTEREST | SIGN-DROP@L44#0 | SIGN-DROP | 44 | WS-DIFF: PIC S9(9)V99 -> 9(9)V9(2) (unsigned) |
| INTEREST | JUST-FLIP@L32#0 | JUST-FLIP | 32 | WS-OVF-SW: JUSTIFIED RIGHT added |
| INTEREST | PIC-WIDEN@L45#0 | PIC-WIDEN | 45 | WS-EARNED: PIC 9(9)V99 -> 9(10)V9(2) (one more integer digit) |
| INTEREST | SIZEERR-ADD@L79#0 | SIZEERR-ADD | 79 | ADD WS-ERR-COUNT: overflow leaves the target unchanged |
| INTEREST | SIZEERR-DROP@L131#0 | SIZEERR-DROP | 131 | ADD WS-BAL-R: [NOT] ON SIZE ERROR removed (silent truncation) |
| INTEREST | SIGN-ADD@L42#0 | SIGN-ADD | 42 | WS-BAL-R: PIC 9(9)V99 -> S9(9)V9(2) (signed) |
| INVOICE | SIZEERR-ADD@L214#0 | SIZEERR-ADD | 214 | COMPUTE WS-TAX-DIFF: overflow leaves the target unchanged |
| INVOICE | PIC-WIDEN@L69#0 | PIC-WIDEN | 69 | WS-TAX-DUE: PIC 9(9) -> 9(10) (one more integer digit) |
| INVOICE | PIC-NARROW@L67#0 | PIC-NARROW | 67 | WS-SUM-LINE-TAX: PIC 9(9) -> 9(8) (one integer digit fewer) |
| INVOICE | PIC-SCALE@L63#0 | PIC-SCALE | 63 | WS-PROD: PIC 9(11) -> 9(11)V9(1) (one more decimal place) |
| INVOICE | SIGN-ADD@L66#0 | SIGN-ADD | 66 | WS-SUBTOTAL: PIC 9(9) -> S9(9) (signed) |
| INVOICE | SIZEERR-ADD@L172#0 | SIZEERR-ADD | 172 | ADD CL-LINE-TAX: overflow leaves the target unchanged |
| INVOICE | PIC-WIDEN@L61#0 | PIC-WIDEN | 61 | WS-BASE: PIC 9(9) -> 9(10) (one more integer digit) |
| INVOICE | JUST-FLIP@L42#0 | JUST-FLIP | 42 | OPT-METHOD: JUSTIFIED RIGHT added |
| INVOICE | PIC-NARROW@L56#0 | PIC-NARROW | 56 | CL-TOT-TAX: PIC 9(9) -> 9(8) (one integer digit fewer) |
| INVOICE | PIC-SCALE@L66#0 | PIC-SCALE | 66 | WS-SUBTOTAL: PIC 9(9) -> 9(9)V9(1) (one more decimal place) |
| INVOICE | SIGN-ADD@L71#0 | SIGN-ADD | 71 | WS-GRAND: PIC 9(10) -> S9(10) (signed) |
| INVUPD | PIC-SCALE@L67#0 | PIC-SCALE | 67 | WS-DELTA: PIC S9(5) -> S9(5)V9(1) (one more decimal place) |
| INVUPD | JUST-FLIP@L58#0 | JUST-FLIP | 58 | TB-DESC: JUSTIFIED RIGHT added |
| INVUPD | LOOP-BOUND@L82#0 | LOOP-BOUND | 82 | PERFORM UNTIL: WITH TEST AFTER |
| INVUPD | SIZEERR-ADD@L157#0 | SIZEERR-ADD | 157 | ADD WS-REJECTS: overflow leaves the target unchanged |
| INVUPD | ALNUM-LEN@L53#0 | ALNUM-LEN | 53 | WS-EOF-SW: length 1 -> 2 |
| INVUPD | SIGN-ADD@L63#0 | SIGN-ADD | 63 | WS-ITEM-COUNT: PIC 99 -> S9(2) (signed) |
| INVUPD | SIZEERR-ADD@L199#0 | SIZEERR-ADD | 199 | ADD WS-REJECTS: overflow leaves the target unchanged |
| INVUPD | ALNUM-LEN@L66#0 | ALNUM-LEN | 66 | WS-SKIP-ITEM: length 4 -> 5 |
| LOANAMT | SIZEERR-ADD@L143#0 | SIZEERR-ADD | 143 | COMPUTE WS-INTEREST: overflow leaves the target unchanged |
| LOANAMT | SIGN-DROP@L39#0 | SIGN-DROP | 39 | WS-PRIN-PART: PIC S9(7)V99 -> 9(7)V9(2) (unsigned) |
| LOANAMT | SIGN-ADD@L44#0 | SIGN-ADD | 44 | WS-TOT-ALT: PIC 9(8)V99 -> S9(8)V9(2) (signed) |
| LOANAMT | PIC-WIDEN@L43#0 | PIC-WIDEN | 43 | WS-TOT-INT: PIC 9(8)V99 -> 9(9)V9(2) (one more integer digit) |
| LOANAMT | PIC-SCALE@L43#0 | PIC-SCALE | 43 | WS-TOT-INT: PIC 9(8)V99 -> 9(8)V9(3) (one more decimal place) |
| LOANAMT | SIZEERR-ADD@L164#0 | SIZEERR-ADD | 164 | ADD WS-TOT-ALT: overflow leaves the target unchanged |
| LOANAMT | SIGN-DROP@L34#0 | SIGN-DROP | 34 | WS-BALANCE: PIC S9(7)V99 -> 9(7)V9(2) (unsigned) |
| LOANAMT | PIC-WIDEN@L33#0 | PIC-WIDEN | 33 | WS-FACTOR: PIC 9(3)V9(9) -> 9(4)V9(9) (one more integer digit) |
| PAYROLL | SIZEERR-ADD@L76#0 | SIZEERR-ADD | 76 | ADD WS-ERR-COUNT: overflow leaves the target unchanged |
| PAYROLL | JUST-FLIP@L26#0 | JUST-FLIP | 26 | IN-DEP-X: JUSTIFIED RIGHT added |
| PAYROLL | SIGN-ADD@L53#0 | SIGN-ADD | 53 | WS-TOT-GROSS: PIC 9(6)V99 -> S9(6)V9(2) (signed) |
| PAYROLL | SIZEERR-ADD@L175#0 | SIZEERR-ADD | 175 | COMPUTE WS-PENSION: overflow leaves the target unchanged |
| PAYROLL | REL-BOUNDARY@L152#0 | REL-BOUNDARY | 152 | IF: > -> >= |
| PAYROLL | PIC-SCALE@L50#1 | PIC-SCALE | 50 | WS-DUES: PIC 9(3)V99 -> 9(3)V9(1) (one decimal place fewer) |
| PAYROLL | PIC-NARROW@L43#0 | PIC-NARROW | 43 | WS-REG-HOURS: PIC 9(3)V9 -> 9(2)V9(1) (one integer digit fewer) |
| PAYROLL | PIC-WIDEN@L44#0 | PIC-WIDEN | 44 | WS-OT1-HOURS: PIC 9(3)V9 -> 9(4)V9(1) (one more integer digit) |
| PRICETBL | SIZEERR-ADD@L157#0 | SIZEERR-ADD | 157 | COMPUTE WS-DISC: overflow leaves the target unchanged |
| PRICETBL | PIC-WIDEN@L51#0 | PIC-WIDEN | 51 | WS-NET: PIC 9(7)V99 -> 9(8)V9(2) (one more integer digit) |
| PRICETBL | SIGN-ADD@L49#0 | SIGN-ADD | 49 | WS-EXT: PIC 9(7)V99 -> S9(7)V9(2) (signed) |
| PRICETBL | REL-BOUNDARY@L160#0 | REL-BOUNDARY | 160 | IF: < -> <= |
| PRICETBL | ALNUM-LEN@L40#0 | ALNUM-LEN | 40 | WS-EOF-SW: length 1 -> 2 |
| PRICETBL | SIZEERR-ADD@L158#0 | SIZEERR-ADD | 158 | SUBTRACT WS-NET: overflow leaves the target unchanged |
| PRICETBL | SIGN-ADD@L51#0 | SIGN-ADD | 51 | WS-NET: PIC 9(7)V99 -> S9(7)V9(2) (signed) |
| SALESRPT | SIZEERR-ADD@L164#0 | SIZEERR-ADD | 164 | ADD WS-COMM-TOTAL: overflow leaves the target unchanged |
| SALESRPT | LOOP-BOUND@L90#0 | LOOP-BOUND | 90 | PERFORM UNTIL: WITH TEST AFTER |
| SALESRPT | PIC-WIDEN@L50#0 | PIC-WIDEN | 50 | WS-AMOUNT: PIC S9(6)V99 -> S9(7)V9(2) (one more integer digit) |
| SALESRPT | JUST-FLIP@L45#0 | JUST-FLIP | 45 | WS-PREV-REGION: JUSTIFIED RIGHT added |
| SALESRPT | ALNUM-LEN@L43#0 | ALNUM-LEN | 43 | WS-OVF-SW: length 1 -> 2 |
| SALESRPT | SIZEERR-ADD@L146#0 | SIZEERR-ADD | 146 | MULTIPLY WS-AMOUNT: overflow leaves the target unchanged |

### heldout — m2-heldout.json（commit 0d660b612c+dirty、選択の種 20261201、入力の種 [20261201]、k=30、2026-11-30）

対象 12 本（指標 1 の入力: eval/results/m1-heldout-toride-rule-python.json、確かめられた 12/12）。列挙 1997、選択 360、stillborn 0（分母から除外）、分母 360。どれかで検出: 216/360 (60.0%)

| 入力の作り方 | 予算 100 | 予算 300 | 予算 1000 |
|---|---|---|---|
| samples | 198/360 (55.0%) | 198/360 (55.0%) | 198/360 (55.0%) |
| random | 110/360 (30.6%) | 115/360 (31.9%) | 132/360 (36.7%) |
| boundary | 89/360 (24.7%) | 111/360 (30.8%) | 121/360 (33.6%) |
| coverage | 203/360 (56.4%) | 207/360 (57.5%) | 215/360 (59.7%) |
| combined | 202/360 (56.1%) | 205/360 (56.9%) | 210/360 (58.3%) |

| 演算子 | 選択 | stillborn | どれかで検出 | samples@1000 | random@1000 | boundary@1000 | coverage@1000 | combined@1000 |
|---|---|---|---|---|---|---|---|---|
| ALNUM-LEN | 18 | 0 | 8/18 (44.4%) | 7/18 (38.9%) | 7/18 (38.9%) | 6/18 (33.3%) | 8/18 (44.4%) | 8/18 (44.4%) |
| ARITH-ORDER | 8 | 0 | 7/8 (87.5%) | 7/8 (87.5%) | 5/8 (62.5%) | 4/8 (50.0%) | 7/8 (87.5%) | 7/8 (87.5%) |
| CONST-NUDGE | 24 | 0 | 24/24 (100.0%) | 23/24 (95.8%) | 15/24 (62.5%) | 14/24 (58.3%) | 24/24 (100.0%) | 24/24 (100.0%) |
| EDIT-PIC | 21 | 0 | 18/21 (85.7%) | 17/21 (81.0%) | 11/21 (52.4%) | 11/21 (52.4%) | 18/21 (85.7%) | 18/21 (85.7%) |
| INIT-VALUE | 23 | 0 | 8/23 (34.8%) | 8/23 (34.8%) | 8/23 (34.8%) | 8/23 (34.8%) | 8/23 (34.8%) | 8/23 (34.8%) |
| JUST-FLIP | 22 | 0 | 2/22 (9.1%) | 2/22 (9.1%) | 2/22 (9.1%) | 2/22 (9.1%) | 2/22 (9.1%) | 2/22 (9.1%) |
| LOOP-BOUND | 20 | 0 | 13/20 (65.0%) | 10/20 (50.0%) | 11/20 (55.0%) | 8/20 (40.0%) | 12/20 (60.0%) | 13/20 (65.0%) |
| MOVE-TRUNC | 3 | 0 | 3/3 (100.0%) | 3/3 (100.0%) | 0/3 (0.0%) | 0/3 (0.0%) | 3/3 (100.0%) | 3/3 (100.0%) |
| PIC-NARROW | 21 | 0 | 14/21 (66.7%) | 12/21 (57.1%) | 11/21 (52.4%) | 9/21 (42.9%) | 14/21 (66.7%) | 14/21 (66.7%) |
| PIC-SCALE | 24 | 0 | 15/24 (62.5%) | 15/24 (62.5%) | 11/24 (45.8%) | 10/24 (41.7%) | 15/24 (62.5%) | 15/24 (62.5%) |
| PIC-WIDEN | 22 | 0 | 8/22 (36.4%) | 7/22 (31.8%) | 5/22 (22.7%) | 5/22 (22.7%) | 8/22 (36.4%) | 7/22 (31.8%) |
| REFMOD-SHIFT | 9 | 0 | 9/9 (100.0%) | 8/9 (88.9%) | 4/9 (44.4%) | 4/9 (44.4%) | 9/9 (100.0%) | 9/9 (100.0%) |
| REL-BOUNDARY | 24 | 0 | 18/24 (75.0%) | 18/24 (75.0%) | 5/24 (20.8%) | 6/24 (25.0%) | 18/24 (75.0%) | 18/24 (75.0%) |
| ROUND-ADD | 15 | 0 | 11/15 (73.3%) | 9/15 (60.0%) | 5/15 (33.3%) | 7/15 (46.7%) | 11/15 (73.3%) | 9/15 (60.0%) |
| ROUND-DROP | 17 | 0 | 14/17 (82.4%) | 14/17 (82.4%) | 9/17 (52.9%) | 9/17 (52.9%) | 14/17 (82.4%) | 14/17 (82.4%) |
| SIGN-ADD | 24 | 0 | 8/24 (33.3%) | 8/24 (33.3%) | 7/24 (29.2%) | 6/24 (25.0%) | 8/24 (33.3%) | 8/24 (33.3%) |
| SIGN-DROP | 15 | 0 | 12/15 (80.0%) | 11/15 (73.3%) | 7/15 (46.7%) | 7/15 (46.7%) | 12/15 (80.0%) | 12/15 (80.0%) |
| SIZEERR-ADD | 24 | 0 | 2/24 (8.3%) | 2/24 (8.3%) | 1/24 (4.2%) | 0/24 (0.0%) | 2/24 (8.3%) | 2/24 (8.3%) |
| SIZEERR-DROP | 10 | 0 | 10/10 (100.0%) | 9/10 (90.0%) | 5/10 (50.0%) | 3/10 (30.0%) | 10/10 (100.0%) | 9/10 (90.0%) |
| STR-DELIM | 6 | 0 | 4/6 (66.7%) | 2/6 (33.3%) | 1/6 (16.7%) | 0/6 (0.0%) | 4/6 (66.7%) | 3/6 (50.0%) |
| THRU-BOUND | 10 | 0 | 8/10 (80.0%) | 6/10 (60.0%) | 2/10 (20.0%) | 2/10 (20.0%) | 8/10 (80.0%) | 7/10 (70.0%) |

どの方法でも未検出: 144 個（分母に残す。等価 mutant かどうかは別に手で調べる）

| プログラム | mutant | 演算子 | 行 | 内容 |
|---|---|---|---|---|
| CHKDIGIT | ROUND-ADD@L225#0 | ROUND-ADD | 225 | COMPUTE WS-REM: ROUNDED added |
| CHKDIGIT | PIC-WIDEN@L46#0 | PIC-WIDEN | 46 | WS-QUOT: PIC 9(4) -> 9(5) (one more integer digit) |
| CHKDIGIT | LOOP-BOUND@L58#1 | LOOP-BOUND | 58 | PERFORM UNTIL: WITH TEST AFTER |
| CHKDIGIT | SIZEERR-ADD@L175#0 | SIZEERR-ADD | 175 | COMPUTE WS-CHECK-N: overflow leaves the target unchanged |
| CHKDIGIT | PIC-SCALE@L48#0 | PIC-SCALE | 48 | WS-CHECK-N: PIC 99 -> 9(2)V9(1) (one more decimal place) |
| CHKDIGIT | INIT-VALUE@L46#0 | INIT-VALUE | 46 | WS-QUOT: VALUE '0' -> '1' |
| CHKDIGIT | ALNUM-LEN@L51#0 | ALNUM-LEN | 51 | WS-DOUBLE-SW: length 1 -> 2 |
| CHKDIGIT | JUST-FLIP@L39#0 | JUST-FLIP | 39 | WS-DIGITS: JUSTIFIED RIGHT added |
| CHKDIGIT | SIGN-ADD@L47#0 | SIGN-ADD | 47 | WS-REM: PIC 99 -> S9(2) (signed) |
| CHKDIGIT | PIC-WIDEN@L47#0 | PIC-WIDEN | 47 | WS-REM: PIC 99 -> 9(3) (one more integer digit) |
| CHKDIGIT | PIC-NARROW@L36#0 | PIC-NARROW | 36 | WS-PARTS: PIC 99 -> 9(1) (one integer digit fewer) |
| CHKDIGIT | SIZEERR-ADD@L164#0 | SIZEERR-ADD | 164 | SUBTRACT WS-PRODUCT: overflow leaves the target unchanged |
| CHKDIGIT | INIT-VALUE@L48#0 | INIT-VALUE | 48 | WS-CHECK-N: VALUE '0' -> '1' |
| CHKDIGIT | ALNUM-LEN@L37#0 | ALNUM-LEN | 37 | WS-PART-1: length 24 -> 25 |
| CHKDIGIT | JUST-FLIP@L17#0 | JUST-FLIP | 17 | WS-SCHEME: JUSTIFIED RIGHT added |
| CHKDIGIT | SIGN-ADD@L44#0 | SIGN-ADD | 44 | WS-PRODUCT: PIC 99 -> S9(2) (signed) |
| COMMCALC | JUST-FLIP@L68#0 | JUST-FLIP | 68 | WS-FLAG-BONUS: JUSTIFIED RIGHT added |
| COMMCALC | INIT-VALUE@L48#0 | INIT-VALUE | 48 | WS-B: VALUE '0' -> '1' |
| COMMCALC | ALNUM-LEN@L44#0 | ALNUM-LEN | 44 | WS-EOF: length 1 -> 2 |
| COMMCALC | REL-BOUNDARY@L173#0 | REL-BOUNDARY | 173 | IF: > -> >= |
| COMMCALC | SIZEERR-ADD@L139#0 | SIZEERR-ADD | 139 | COMPUTE WS-SLICE: overflow leaves the target unchanged |
| COMMCALC | JUST-FLIP@L36#0 | JUST-FLIP | 36 | PAY-ID: JUSTIFIED RIGHT added |
| INSPREM | SIZEERR-ADD@L95#0 | SIZEERR-ADD | 95 | ADD WS-ACCEPT-CNT: overflow leaves the target unchanged |
| INSPREM | JUST-FLIP@L24#0 | JUST-FLIP | 24 | APP-RIDERS-X: JUSTIFIED RIGHT added |
| INSPREM | SIGN-ADD@L34#0 | SIGN-ADD | 34 | WS-LINES: PIC 9(3) -> S9(3) (signed) |
| INSPREM | THRU-BOUND@L159#0 | THRU-BOUND | 159 | WHEN ... THRU: low bound 60 -> 61 |
| INSPREM | LOOP-BOUND@L66#1 | LOOP-BOUND | 66 | PERFORM UNTIL: WITH TEST AFTER |
| INSPREM | INIT-VALUE@L38#0 | INIT-VALUE | 38 | WS-UNITS: VALUE '0' -> '1' |
| INSPREM | SIGN-DROP@L45#0 | SIGN-DROP | 45 | WS-NET-ANNUAL: PIC S9(7)V99 -> 9(7)V9(2) (unsigned) |
| INSPREM | EDIT-PIC@L62#0 | EDIT-PIC | 62 | PR-DUE: PIC *,***,**9 -> *,***,*99 (zero suppression ends one position earlier) |
| INSPREM | ALNUM-LEN@L26#0 | ALNUM-LEN | 26 | WS-DONE-FLAG: length 1 -> 2 |
| INSPREM | PIC-NARROW@L45#0 | PIC-NARROW | 45 | WS-NET-ANNUAL: PIC S9(7)V99 -> S9(6)V9(2) (one integer digit fewer) |
| INSPREM | SIZEERR-ADD@L205#0 | SIZEERR-ADD | 205 | COMPUTE WS-SIZE-ADJ: overflow leaves the target unchanged |
| INSPREM | SIGN-ADD@L55#0 | SIGN-ADD | 55 | WS-TOTAL-DUE: PIC 9(8) -> S9(8) (signed) |
| INSPREM | ROUND-DROP@L221#0 | ROUND-DROP | 221 | COMPUTE WS-MODAL-EXACT: ROUNDED removed (truncate) |
| INSPREM | ALNUM-LEN@L28#0 | ALNUM-LEN | 28 | WS-RESULT: length 1 -> 2 |
| LOYALTY | REL-BOUNDARY@L229#0 | REL-BOUNDARY | 229 | IF: >= -> > |
| LOYALTY | SIZEERR-ADD@L153#0 | SIZEERR-ADD | 153 | COMPUTE WS-PTS: overflow leaves the target unchanged |
| LOYALTY | JUST-FLIP@L57#0 | JUST-FLIP | 57 | MB-NAME: JUSTIFIED RIGHT added |
| LOYALTY | SIGN-DROP@L61#0 | SIGN-DROP | 61 | MB-BALANCE: PIC S9(7) -> 9(7) (unsigned) |
| LOYALTY | PIC-WIDEN@L49#0 | PIC-WIDEN | 49 | WS-ODD-YEN: PIC 99 -> 9(3) (one more integer digit) |
| LOYALTY | PIC-NARROW@L38#0 | PIC-NARROW | 38 | WS-R4: PIC 9(3) -> 9(2) (one integer digit fewer) |
| LOYALTY | SIZEERR-ADD@L136#0 | SIZEERR-ADD | 136 | ADD MB-EXPIRED: overflow leaves the target unchanged |
| LOYALTY | JUST-FLIP@L34#0 | JUST-FLIP | 34 | WS-DATE-OK: JUSTIFIED RIGHT added |
| LOYALTY | SIGN-ADD@L49#0 | SIGN-ADD | 49 | WS-ODD-YEN: PIC 99 -> S9(2) (signed) |
| LOYALTY | PIC-WIDEN@L50#0 | PIC-WIDEN | 50 | WS-PTS: PIC 9(7) -> 9(8) (one more integer digit) |
| PENSION | SIZEERR-ADD@L139#0 | SIZEERR-ADD | 139 | COMPUTE WS-INT-T: overflow leaves the target unchanged |
| PENSION | SIGN-DROP@L49#0 | SIGN-DROP | 49 | WS-DIFF: PIC S9(7)V99 -> 9(7)V9(2) (unsigned) |
| PENSION | INIT-VALUE@L41#0 | INIT-VALUE | 41 | WS-QUOT: VALUE '0' -> '1' |
| PENSION | JUST-FLIP@L33#0 | JUST-FLIP | 33 | WS-OVERFLOW: JUSTIFIED RIGHT added |
| PENSION | PIC-SCALE@L49#0 | PIC-SCALE | 49 | WS-DIFF: PIC S9(7)V99 -> S9(7)V9(3) (one more decimal place) |
| PENSION | PIC-NARROW@L56#0 | PIC-NARROW | 56 | WS-LEVEL: PIC 9(9) -> 9(8) (one integer digit fewer) |
| PENSION | PIC-WIDEN@L44#0 | PIC-WIDEN | 44 | WS-YEAR-CONTRIB: PIC 9(8) -> 9(9) (one more integer digit) |
| PENSION | ALNUM-LEN@L30#0 | ALNUM-LEN | 30 | WS-VALID: length 1 -> 2 |
| PENSION | ARITH-ORDER@L137#1 | ARITH-ORDER | 137 | COMPUTE WS-INT-R: quotient truncated to an integer |
| PENSION | SIZEERR-ADD@L183#0 | SIZEERR-ADD | 183 | DIVIDE WS-LEVEL: overflow leaves the target unchanged |
| PENSION | REL-BOUNDARY@L188#0 | REL-BOUNDARY | 188 | WHEN: >= -> > |
| PENSION | INIT-VALUE@L58#0 | INIT-VALUE | 58 | WS-GRADE: VALUE SPACE -> ZERO |
| PENSION | JUST-FLIP@L58#0 | JUST-FLIP | 58 | WS-GRADE: JUSTIFIED RIGHT added |
| REFORMAT | STR-DELIM@L223#0 | STR-DELIM | 223 | INSPECT REPLACING LEADING -> ALL |
| REFORMAT | SIZEERR-ADD@L120#0 | SIZEERR-ADD | 120 | ADD WS-REJECTED: overflow leaves the target unchanged |
| REFORMAT | ROUND-ADD@L228#0 | ROUND-ADD | 228 | COMPUTE HR-BALANCE: ROUNDED added |
| REFORMAT | LOOP-BOUND@L87#0 | LOOP-BOUND | 87 | PERFORM UNTIL: WITH TEST AFTER |
| REFORMAT | INIT-VALUE@L51#0 | INIT-VALUE | 51 | WS-PREF-N: VALUE '0' -> '1' |
| REFORMAT | SIGN-ADD@L49#0 | SIGN-ADD | 49 | WS-HYPHENS: PIC 99 -> S9(2) (signed) |
| REFORMAT | REL-BOUNDARY@L202#0 | REL-BOUNDARY | 202 | IF: < -> <= |
| REFORMAT | PIC-WIDEN@L51#0 | PIC-WIDEN | 51 | WS-PREF-N: PIC 99 -> 9(3) (one more integer digit) |
| REFORMAT | JUST-FLIP@L30#0 | JUST-FLIP | 30 | WS-REJECT-FLAG: JUSTIFIED RIGHT added |
| REFORMAT | STR-DELIM@L206#1 | STR-DELIM | 206 | STRING WS-POST-2: DELIMITED BY SIZE -> SPACE |
| REFORMAT | SIZEERR-ADD@L125#0 | SIZEERR-ADD | 125 | ADD WS-WRITTEN: overflow leaves the target unchanged |
| REFORMAT | SIGN-ADD@L56#0 | SIGN-ADD | 56 | WS-BAL-START: PIC 99 -> S9(2) (signed) |
| SALESAGG | SIZEERR-ADD@L160#0 | SIZEERR-ADD | 160 | ADD WS-BR-QTY: overflow leaves the target unchanged |
| SALESAGG | JUST-FLIP@L45#0 | JUST-FLIP | 45 | WS-FIRST-SW: JUSTIFIED RIGHT added |
| SALESAGG | SIGN-ADD@L56#0 | SIGN-ADD | 56 | WS-BR-QTY: PIC 9(6) -> S9(6) (signed) |
| SALESAGG | PIC-WIDEN@L66#0 | PIC-WIDEN | 66 | WS-GR-AMT: PIC S9(10) -> S9(11) (one more integer digit) |
| SALESAGG | SIZEERR-ADD@L188#0 | SIZEERR-ADD | 188 | ADD WS-RG-AMT: overflow leaves the target unchanged |
| SALESAGG | INIT-VALUE@L72#0 | INIT-VALUE | 72 | WS-SHARE: VALUE '0' -> '1' |
| SALESAGG | JUST-FLIP@L43#0 | JUST-FLIP | 43 | WS-EOF-SW: JUSTIFIED RIGHT added |
| SALESAGG | SIGN-ADD@L61#0 | SIGN-ADD | 61 | WS-RG-QTY: PIC 9(7) -> S9(7) (signed) |
| SALESAGG | PIC-SCALE@L62#0 | PIC-SCALE | 62 | WS-RG-AMT: PIC S9(9) -> S9(9)V9(1) (one more decimal place) |
| SALESAGG | PIC-WIDEN@L56#0 | PIC-WIDEN | 56 | WS-BR-QTY: PIC 9(6) -> 9(7) (one more integer digit) |
| SHIPFEE | ROUND-DROP@L161#0 | ROUND-DROP | 161 | COMPUTE WS-SURCHARGE: ROUNDED removed (truncate) |
| SHIPFEE | PIC-WIDEN@L52#0 | PIC-WIDEN | 52 | WS-CHG-G: PIC 9(8) -> 9(9) (one more integer digit) |
| SHIPFEE | JUST-FLIP@L68#0 | JUST-FLIP | 68 | QL-ZONE: JUSTIFIED RIGHT added |
| SHIPFEE | LOOP-BOUND@L84#0 | LOOP-BOUND | 84 | PERFORM UNTIL: WITH TEST AFTER |
| SHIPFEE | SIZEERR-ADD@L140#0 | SIZEERR-ADD | 140 | DIVIDE WS-CHG-KG: overflow leaves the target unchanged |
| SHIPFEE | EDIT-PIC@L76#0 | EDIT-PIC | 76 | QL-GROSS: PIC Z,ZZZ,ZZ9 -> Z,ZZZ,Z99 (zero suppression ends one position earlier) |
| SHIPFEE | ALNUM-LEN@L41#0 | ALNUM-LEN | 41 | WS-EOF-SW: length 1 -> 2 |
| SHIPFEE | INIT-VALUE@L57#0 | INIT-VALUE | 57 | WS-EXCESS: VALUE '0' -> '1' |
| SHIPFEE | SIGN-ADD@L59#0 | SIGN-ADD | 59 | WS-INS-FEE: PIC 9(6) -> S9(6) (signed) |
| SHIPFEE | PIC-WIDEN@L59#0 | PIC-WIDEN | 59 | WS-INS-FEE: PIC 9(6) -> 9(7) (one more integer digit) |
| SHIPFEE | PIC-NARROW@L61#0 | PIC-NARROW | 61 | WS-NET: PIC 9(7) -> 9(6) (one integer digit fewer) |
| SHIPFEE | SIZEERR-ADD@L196#0 | SIZEERR-ADD | 196 | ADD WS-RUN-TOTAL: overflow leaves the target unchanged |
| SHIPFEE | PIC-SCALE@L59#0 | PIC-SCALE | 59 | WS-INS-FEE: PIC 9(6) -> 9(6)V9(1) (one more decimal place) |
| SHIPFEE | THRU-BOUND@L163#1 | THRU-BOUND | 163 | WHEN ... THRU: high bound 2 -> 1 |
| SHIPFEE | SIGN-ADD@L63#0 | SIGN-ADD | 63 | WS-RUN-TOTAL: PIC 9(8) -> S9(8) (signed) |
| STOCKVAL | SIZEERR-ADD@L141#0 | SIZEERR-ADD | 141 | SUBTRACT IT-VALUE: overflow leaves the target unchanged |
| STOCKVAL | JUST-FLIP@L55#0 | JUST-FLIP | 55 | LL-ITEM: JUSTIFIED RIGHT added |
| STOCKVAL | ROUND-DROP@L139#0 | ROUND-DROP | 139 | COMPUTE WS-MOVE-VALUE: ROUNDED removed (truncate) |
| STOCKVAL | INIT-VALUE@L46#0 | INIT-VALUE | 46 | WS-COUNT-DIFF: VALUE '0' -> '1' |
| STOCKVAL | ROUND-ADD@L142#0 | ROUND-ADD | 142 | COMPUTE WS-MOVE-VALUE: ROUNDED added |
| STOCKVAL | PIC-SCALE@L45#0 | PIC-SCALE | 45 | WS-MOVE-VALUE: PIC S9(9)V99 -> S9(9)V9(3) (one more decimal place) |
| STOCKVAL | LOOP-BOUND@L81#0 | LOOP-BOUND | 81 | PERFORM VARYING ... UNTIL: > -> >= |
| STOCKVAL | ROUND-ADD@L160#0 | ROUND-ADD | 160 | COMPUTE WS-MOVE-VALUE: ROUNDED added |
| STOCKVAL | PIC-SCALE@L47#0 | PIC-SCALE | 47 | WS-DUST: PIC S9(9)V99 -> S9(9)V9(3) (one more decimal place) |
| TAXWHLD | SIZEERR-ADD@L182#0 | SIZEERR-ADD | 182 | MULTIPLY WS-TAXABLE: overflow leaves the target unchanged |
| TAXWHLD | INIT-VALUE@L56#0 | INIT-VALUE | 56 | WS-SOC: VALUE '0' -> '1' |
| TAXWHLD | JUST-FLIP@L48#0 | JUST-FLIP | 48 | WS-AT-END: JUSTIFIED RIGHT added |
| TAXWHLD | SIGN-ADD@L41#0 | SIGN-ADD | 41 | PS-GROSS: PIC 9(8) -> S9(8) (signed) |
| TAXWHLD | PIC-SCALE@L65#0 | PIC-SCALE | 65 | WS-BRACKET: PIC 9 -> 9(1)V9(1) (one more decimal place) |
| TAXWHLD | PIC-NARROW@L58#0 | PIC-NARROW | 58 | WS-DEP-DED: PIC 9(7) -> 9(6) (one integer digit fewer) |
| TAXWHLD | ALNUM-LEN@L48#0 | ALNUM-LEN | 48 | WS-AT-END: length 1 -> 2 |
| TAXWHLD | SIZEERR-ADD@L204#0 | SIZEERR-ADD | 204 | COMPUTE WS-BASE-TAX: overflow leaves the target unchanged |
| TAXWHLD | INIT-VALUE@L58#0 | INIT-VALUE | 58 | WS-DEP-DED: VALUE '0' -> '1' |
| TAXWHLD | JUST-FLIP@L39#0 | JUST-FLIP | 39 | PS-EMP: JUSTIFIED RIGHT added |
| TAXWHLD | SIGN-ADD@L78#0 | SIGN-ADD | 78 | DT-BRACKET: PIC 9 -> S9(1) (signed) |
| TAXWHLD | PIC-SCALE@L57#1 | PIC-SCALE | 57 | WS-SOC-FRAC: PIC V9(5) -> V9(4) (one decimal place fewer) |
| TAXWHLD | PIC-WIDEN@L55#0 | PIC-WIDEN | 55 | WS-SOC-RAW: PIC 9(7)V9(5) -> 9(8)V9(5) (one more integer digit) |
| TIMECARD | SIGN-ADD@L39#0 | SIGN-ADD | 39 | WD-WORKED: PIC 9(4) -> S9(4) (signed) |
| TIMECARD | INIT-VALUE@L51#0 | INIT-VALUE | 51 | WS-DX: VALUE '0' -> '1' |
| TIMECARD | SIZEERR-ADD@L174#0 | SIZEERR-ADD | 174 | ADD WS-OUT-MIN: overflow leaves the target unchanged |
| TIMECARD | JUST-FLIP@L45#0 | JUST-FLIP | 45 | WS-CUR-EMP: JUSTIFIED RIGHT added |
| TIMECARD | PIC-WIDEN@L58#0 | PIC-WIDEN | 58 | WS-SPAN: PIC 9(4) -> 9(5) (one more integer digit) |
| TIMECARD | ALNUM-LEN@L41#0 | ALNUM-LEN | 41 | WS-END-SW: length 1 -> 2 |
| TIMECARD | LOOP-BOUND@L83#1 | LOOP-BOUND | 83 | PERFORM UNTIL: WITH TEST AFTER |
| TIMECARD | INIT-VALUE@L57#0 | INIT-VALUE | 57 | WS-OUT-MIN: VALUE '0' -> '1' |
| TIMECARD | SIZEERR-ADD@L160#0 | SIZEERR-ADD | 160 | COMPUTE WS-IN-MIN: overflow leaves the target unchanged |
| TIMECARD | JUST-FLIP@L41#0 | JUST-FLIP | 41 | WS-END-SW: JUSTIFIED RIGHT added |
| TIMECARD | PIC-SCALE@L55#0 | PIC-SCALE | 55 | WS-R: PIC 99 -> 9(2)V9(1) (one more decimal place) |
| UTILBILL | PIC-WIDEN@L51#0 | PIC-WIDEN | 51 | WS-TIER-WIDTH: PIC 9(6) -> 9(7) (one more integer digit) |
| UTILBILL | JUST-FLIP@L37#0 | JUST-FLIP | 37 | WS-END-SW: JUSTIFIED RIGHT added |
| UTILBILL | SIZEERR-ADD@L150#0 | SIZEERR-ADD | 150 | SUBTRACT WS-SUBTOTAL: overflow leaves the target unchanged |
| UTILBILL | EDIT-PIC@L71#0 | EDIT-PIC | 71 | ED-TAX: PIC Z,ZZZ,ZZ9 -> Z,ZZZ,Z99 (zero suppression ends one position earlier) |
| UTILBILL | INIT-VALUE@L56#0 | INIT-VALUE | 56 | WS-FUEL-RATE: VALUE '0' -> '1' |
| UTILBILL | SIGN-ADD@L55#0 | SIGN-ADD | 55 | WS-ENERGY: PIC 9(8)V99 -> S9(8)V9(2) (signed) |
| UTILBILL | REL-BOUNDARY@L84#0 | REL-BOUNDARY | 84 | IF: >= -> > |
| UTILBILL | PIC-WIDEN@L57#0 | PIC-WIDEN | 57 | WS-FUEL-AMT: PIC S9(7)V99 -> S9(8)V9(2) (one more integer digit) |
| UTILBILL | PIC-NARROW@L44#0 | PIC-NARROW | 44 | WS-ERR-CNT: PIC 9(4) -> 9(3) (one integer digit fewer) |
| UTILBILL | JUST-FLIP@L39#0 | JUST-FLIP | 39 | WS-MIN-SW: JUSTIFIED RIGHT added |
| UTILBILL | LOOP-BOUND@L77#0 | LOOP-BOUND | 77 | PERFORM UNTIL: WITH TEST AFTER |
| UTILBILL | SIZEERR-ADD@L93#0 | SIZEERR-ADD | 93 | ADD WS-LINE-CNT: overflow leaves the target unchanged |
| UTILBILL | ALNUM-LEN@L37#0 | ALNUM-LEN | 37 | WS-END-SW: length 1 -> 2 |
| UTILBILL | SIGN-ADD@L53#0 | SIGN-ADD | 53 | WS-TIER-AMT: PIC 9(8)V99 -> S9(8)V9(2) (signed) |
| UTILBILL | REL-BOUNDARY@L185#0 | REL-BOUNDARY | 185 | IF: > -> >= |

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

- 指標 2: dev の種を変えた 3 回（任意）
- 指標 1: heldout / toride-loop / python（探索的・任意）
- 指標 2: heldout の種を変えた 3 回（任意）
- 指標 4（1 コマンド）: この一覧のスクリプトでは測らない（`toride migrate` を別に実行して記録する）
- NIST COBOL-85: 取得できず未使用（eval/PROTOCOL.md）
