# 差分テスト（`toride.migrate.difftest`）

移行後のプログラム（Python / Java / 任意のコマンド）が、元の COBOL と同じ動作をするかを、大量の入力で突き合わせて確かめる部品。
DESIGN.md の契約 1〜3 の実装。stdlib だけで動く（`cobc` は必須、`javac`・`gcc/gcov` は「あれば使う」）。

**言えること・言えないこと**：ここで分かるのは「試した入力では違いが見つからなかった」まで。**「同じ動作だと証明した」とは言えない**（報告の JSON にも `note` として毎回入る）。

## 使い方

```
python -m toride.migrate.difftest --cobol orig.cob --python m.py \
    --strategy all --budget 1000 --seed 0 --samples eval/corpus/dev/PROG --json out.json
# --java DIR [--main-class Main] / --cmd 実行ファイル 引数...（最後に置く）
# 終了コード: 0 = 違いなし / 1 = 違いあり / 2 = 準備の失敗（コンパイルエラーなど）
```

主な追加オプション：`--malformed-rate r`（random に壊れた入力を混ぜる）、`--literal-rate r`（random に、ソースから拾った定数を使わせる。既定 0）、
`--timeout 秒`、`--jobs n`（COBOL 側の並列実行）、`--save-failures DIR`（違いの出た入力を契約 2 の JSON で保存）、`--print-spec`（読み取った入力仕様を表示）。

Python から：

```python
from toride.migrate.difftest import (CobolTarget, PythonTarget, CobolCoverageProbe,
                                     extract_input_spec, generate, differential_test, save_failures)
spec = extract_input_spec("orig.cob")
with CobolTarget("orig.cob") as ref, PythonTarget("m.py") as cand, CobolCoverageProbe("orig.cob") as probe:
    cases = generate("coverage", spec, 1000, seed=0, feedback=probe.signature)   # "random" / "boundary" も同じ形
    report = differential_test(ref, cand, cases)
    print(report.render()); print(probe.line_coverage().to_dict())
    save_failures(report, "regress/")
```

## しくみ

1. **入力仕様を読む**（`inputspec.py`）。COBOL を字句の並びとして軽く走査するだけ（構文解析はしない。`toride.migrate.cobol` に依存しないので、変換器が読めないプログラムでも検証できる）。
   取り出すもの：`ACCEPT` の並びと受け取る項目のバイト配置（集団項目なら下位項目の位置・長さ・PIC の種類・桁・小数・符号）、`OPEN INPUT` されるファイルの名前とレコード配置、
   比較・88 レベル・`EVALUATE WHEN` に出てくる定数、ループを終わらせる値（`UNTIL` の条件から）。
   よくある書き方も拾う：`PIC X` を数値で `REDEFINES` したもの／`IS NUMERIC` で調べる `PIC X`（数値として作る）、`UNSTRING ... DELIMITED BY ","`（区切り形式として作る）、`VALUE` で埋めた表のキー。
   分からないものは「80 バイトの文字の行」に落とす（例外は出さない）。
2. **入力を作る**（`generators/`）。3 つとも `generate(strategy, spec, budget, seed, ...)` で、seed が同じなら同じ入力。
   - `random`：項目ごとの値の範囲から無作為に（数字は PIC の桁内、X は印字可能な ASCII と一部 SJIS）。既定では**ソースの定数を知らない素のランダム**（比較の基準線）。
   - `boundary`：項目ごとの境界値（0、1、最大、最大−1、負の最小、**拾った定数とその ±1**、丸めで差が出る …5、空白、長さちょうど／1 つ超過、項目の境目をまたぐ SJIS 文字）を、
     まず 1 項目ずつ、次に 2 項目の組、最後に複数レコードの並びで組み合わせる。レコード数 0・1・多数、行の長さ、ファイルなし・空・末尾改行なしも入る。
   - `coverage`：カバレッジで導く変異探索（AFL 風）。新しい経路に届いた入力だけ残して、項目単位（仕様を使う）とバイト単位で変異させる。種はサンプル入力＋少数の境界値・ランダム。
     予算は「実行した入力の数」で、実行した入力はすべてテストケースとして返す（3 方式を同じコストで比べるため）。
3. **実行する**（`targets.py`）。どれも「ケースごとに新しい一時ディレクトリ → 入力ファイルを置く → 実行 → 新しくできた／内容が変わったファイルを集める」。
   - `CobolTarget`：`cobc -x` で 1 回だけコンパイル（内容のハッシュでキャッシュ）。ケースごとに 1 プロセス。時間切れでプロセスグループごと kill。
   - `PythonTarget`：常駐のワーカーがモジュールを 1 回だけコンパイルし、**ケースごとに fork した子プロセス**の新しい名前空間で `run()` を呼ぶ。
     グローバル変数・import 済みモジュールの状態・カレントディレクトリ・`sys.exit` は次のケースに持ち越されない。例外・`sys.exit`・`os._exit` は記録して続行。時間切れは子だけを kill。
   - `JavaTarget`：`javac` で 1 回コンパイルし、1 つの JVM（`java/TorideBatchDriver.java`）がケースごとに新しい ClassLoader で `run` を呼ぶ。
     時間切れ・`run` の中の `System.exit` は JVM の再起動 1 回で記録。
   - `CommandTarget`：任意の実行ファイル（stdin / stdout / カレントディレクトリの約束）。
4. **突き合わせる**（`testcase.compare` / `engine.differential_test`）。stdout のバイト列・終了コード・書かれたファイルを厳密に比べる（stderr は記録だけ）。
   違いは「どのチャネルか・最初に違うバイト位置と行・前後の内容」で報告し、最初の数件は行・レコードを削って小さくする。元（COBOL）が時間切れ・異常終了した入力は比べられないので数だけ数える。

## カバレッジの測り方（どれを選んだか）

カバレッジは**元の COBOL プログラム**で測る（変換結果に依存しない。ランダム・境界値の入力集合のカバレッジも同じ物差しで測れる）。2 案を実測して `gcov` を選んだ。

| 案 | 作り方 | 分かること | 1 回あたりの負荷（calc.cob、この環境で実測） |
|---|---|---|---|
| **gcov（採用）** | `cobc -x -g -save-temps -A --coverage -Q --coverage` | 分岐（arc）ごとの回数＋ COBOL の**行**カバレッジ（cobc が `#line` を出すので gcov の行がそのまま COBOL の行）。実行されなかった行も分かる | 短い入力 3.26 → 3.41 ms（+5%）、1,900 レコード 5.89 → 6.54 ms（+11%） |
| trace（予備） | `cobc -x -ftraceall` ＋ `COB_SET_TRACE=Y` `COB_TRACE_FILE=…` | 実行した文の行番号だけ（実行されなかった行の総数は分からない） | 短い入力 3.84 ms（+18%）、1,900 レコード 36.5 ms（**6.2 倍**、トレース 3.7 MB） |

gcov 案では、ケースごとに `gcov` コマンドは起動しない。実行のたびに `prog.gcda`（1〜2 KB）へ回数が足し込まれるので、それを直接読んで前回との差を取り、
「どの arc を何回くらい通ったか」（回数は 1, 2, 3, 4–7, 8–15, … の段階）を探索の手がかりにする。行の報告が要るときだけ `gcov -t` を 1 回呼ぶ（数 ms）。
ハーネス込みの速度は、計測なし 238 件/秒に対して gcov 付き 221 件/秒（下の表）。gcc / gcov が無い環境では自動で trace 案に切り替わる（`--probe` で指定も可）。
注意：回数は正常終了のときだけ書かれるので、時間切れで kill した実行のカバレッジは取れない（その入力は探索に残さない）。

Python 側にも任意の第 2 の手がかりがある：`PythonTarget(..., coverage=True)` で、ワーカー内の `sys.settrace` により対象モジュールの行と行間の遷移を記録する
（`Observation.coverage`、`PythonTarget.coverage_signature(case)` を `feedback=` に渡せる）。

## 速度（この環境・4 コアを他の作業と共有・1 ケース平均 241 バイトの入力・1,000 件）

| 対象 | 件/秒 |
|---|---|
| CobolTarget（1 並列） | 238 |
| CobolTarget（`jobs=3`） | 619 |
| PythonTarget | 612（`coverage=True` で 459） |
| JavaTarget | 714 |
| CommandTarget（`python calc.py` を毎回起動） | 56 |
| COBOL カバレッジ計測（gcov / trace） | 221 / 206 |

CLI で `--strategy all --budget 1000`（3 方式 × 1,000 件、カバレッジ計測込み）は calc.cob で約 33 秒。

## 分かっている限界

- **証明ではない**。試した入力の範囲でしか言えない。到達に特別な入力が要る分岐（例：金額がちょうど 1000.00）は、境界値が定数を拾えなければ見逃す。
- 入力仕様は近似。`ACCEPT` の実行順は分からないので「ループの外は 1 回、ループの中は繰り返し」と仮定する。集団項目同士の `REDEFINES`（レコードの別の見方）は主の見方だけ使う。
  部分参照の比較（`X(4:1) = "-"`）の位置は見ない。`COPY` は展開しない。
- 入力ループの終わりの印を見つけられず、入力の終わりでも止まらないプログラムは、時間切れ（既定 5 秒）で数えるだけになる。印が `UNTIL` から読めた場合は、3 方式とも必ず印を付ける。
- GnuCOBOL 3.1.2 は `ACCEPT` で 0x03 を読むと SIGINT で落ち、出力がどこまで残るかが接続先（パイプ／ファイル）で変わる。こういう実行は基準にできないので `reference_error` として比較から外す。
- 「書かれたファイル」は実行後の内容で判定する（同じ内容で書き直したファイル、削除されたファイルは検出しない）。
- PythonTarget は `os.fork` が要る（POSIX）。JavaTarget はスレッドを止められないので、時間切れのたびに JVM を起動し直す（実測で約 0.1 秒）。
- 元と移行先が**同じ間違い**を共有していれば見つからない。日時・乱数など非決定的な入力は対象外（契約 1）。

## テスト

`python -m pytest tests/migrate/difftest`（cobc / javac / gcov が無ければ該当テストは skip）。
自作の COBOL 2 本（`tests/migrate/difftest/programs/calc.cob`：標準入力・丸め・しきい値、`filesum.cob`：ファイル入出力・符号付き・切り捨て）と、
手書きの忠実な Python / Java、わざと 1 か所だけ違えた版（銀行丸め、切り捨て忘れ、境界でだけ効く 1 つずれ）で、
「忠実 → 違いなし」「違えた版 → どれかの方式が検出」「seed 固定で同じ入力」「時間切れ」「状態の持ち越しなし」などを確かめている。
