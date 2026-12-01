# `toride migrate` — 1 コマンドで移行・検証・報告（プラグイン C）

古いプロジェクトのディレクトリを渡すと、プログラムごとに **翻訳 → ビルド → 元の COBOL との差分テスト → SAST 差分** を行い、
結果を 1 枚の HTML と JSON にまとめる（要件の成功指標 4）。核は stdlib だけ。`cobc`（GnuCOBOL）は検証に必須、`javac`/`java` は Java に必須、
`gcov`・bandit・semgrep は「あれば使う」。

## 使い方

```
toride migrate <path> [--lang python|java|both] [--translator rule|provided|external]
               [--budget N] [--strategies random,boundary,coverage] [--seed S]
               [--malformed-rate r] [--jobs N] [--out DIR]
# 例
python -m toride.cli migrate legacy/ --lang java
python -m toride.cli migrate legacy/PAYROLL.cob --lang both --budget 1000
# 既にある翻訳 1 組だけを確かめる
toride verify --cobol X.cob (--python m.py | --java DIR) [--samples DIR] [--cases DIR]
```

- `<path>`：ディレクトリ（`*.cob` `*.cbl` `*.cobol` を再帰的に探す。隠しディレクトリと `--out` の中は見ない）か、1 つのファイル。
  `<NAME>/<NAME>.cob` の形（またはプログラムが 1 本だけのディレクトリ）で、隣に `sample/`・`samples_extra/<n>/`（`stdin.txt`・`files/`）があれば、入力の種として使う。
- 既定：言語 python、翻訳 rule、3 方式（random・boundary・coverage）を各 300 件 ＋ サンプル、seed 0（同じ seed なら同じ入力）、`--malformed-rate 0`。
- そのほか：`--timeout`（1 入力の秒数、既定 5）、`--program-timeout`（1 プログラムの目安、既定 900 秒。超えたら打ち切って、そこまでを報告）、
  `--jobs`（同時に処理するプログラム数、既定 2）、`--no-sast`、`--no-samples`、`--main-class`、`--no-html`。
- 終了コード：**0 = 全プログラムが verified かつ SAST の持ち込み 0 件**、1 = それ以外（要確認）、2 = 使い方の誤り。
- 1 本が失敗しても、ほかのプログラムは最後まで処理する。

## 状態と、それが言っていること・言っていないこと

言語ごとに 1 つの状態が付く。`--lang both` のとき、プログラムの状態は 2 言語のうち悪いほう。

| 状態 | 言っていること | 言っていないこと |
|---|---|---|
| `verified` | 「N 件の入力で差なし」。cobc で作った元の実行結果と、stdout・終了コード・書かれたファイルがバイト単位で一致した | **同じと証明したわけではない**。試していない入力については何も言えない。元と移行先が同じ間違いをしていれば見つからない |
| `different` | 動作が違う入力が 1 件以上あった。反例を保存した | 違いが「移行先の誤り」とは限らない（未定義の動作・不正な入力での違いも含む）。件数は違いの種類の数ではない |
| `unsupported` | 規則ベースの変換器が、対象外の構文（名前と行番号）で止まった。黙って飛ばすことはしない | そのプログラムが移行できない、という意味ではない（`provided` / `external` なら可能かもしれない） |
| `translate-failed` | 翻訳が得られなかった（COBOL を読めない・持ち込みが置かれていない・外部コマンドが失敗） | — |
| `build-failed` | 移行後のコードがコンパイル／読み込みできない（javac が無い場合もここ） | — |
| `no-reference` | 元の COBOL を実行できず（cobc が無い、または元がコンパイルできない）、**検証できなかった**。翻訳は出力するが **UNVERIFIED（未検証）** | 翻訳が正しいとも誤りとも言っていない |
| `not-compared` | 元が完走した入力が 0 件で、何も比べられなかった | 同上 |
| `internal-error` | toride 自身がそのプログラムで失敗した（`migrate.json` に traceback） | — |

SAST 差分（docs/SAST.md）は翻訳ができたものすべてに行う（検証できなかったものにも）。報告するのは「移行で新しく入った分類（持ち込み）」で、
言えるのは「検査ツールの既知パターンでは見つからなかった」まで。**脆弱性がないことの証明ではない**。元からあった分類（引き継ぎ）は表と `migrate.json` に残す。

## 翻訳の方法（`--translator`）

| 値 | 中身 |
|---|---|
| `rule`（既定） | 同梱の規則ベース変換器（docs/COBOL_SUBSET.md の範囲）。無料・オフライン・決定的 |
| `provided` | 持ち込みの翻訳（人や他のツールが訳したもの）を検証だけする。`--provided-dir D` の `D/<NAME>/<lang>/` に置く。Python は `run(stdin, stdout, workdir)` を持つモジュール（`<name>.py` か `main.py`）、Java は `Main.java`（DESIGN.md の契約 3）。出力先にコピーして使う |
| `external` | 利用者が指定したコマンドに訳させる。**既定ではオフ**で、`--translator external --translator-cmd "…"` を両方書いたときだけ動く |

### `external` とプライバシー

- `--translator-cmd "python my_ai.py {src} {out} {lang} {feedback}"` のように書く。`{src}`＝COBOL のパス、`{out}`＝翻訳を書き出すディレクトリ、`{lang}`＝`python`/`java`、`{name}`＝プログラム名、
  `{feedback}`＝反例のテキストファイル（最初の呼び出しでは空文字列）。`{src}` と `{out}` は必須。
- コマンドは `shlex` で 1 回だけ分割し、**シェルを通さずに**実行する。置き換えは分割後の引数の中で行うので、パスに空白や記号があっても別の引数・別のコマンドにはならない。
- toride 自身はクラウドのクライアントを持たず、API キーも要らず、何も送信しない。**ソースコードをどこへ送るかは、そのコマンドを選んだ利用者の判断**になる。
  実行時に「COBOL のソースを利用者が指定した外部コマンドに渡す」という注意を 1 行出す。
- `--repair-rounds K`（既定 0、最大 5）：`different` か `build-failed` のとき、最小化した反例（入力・期待する出力・実際の出力）を `{feedback}` で渡して訳し直させ、もう一度すべての入力で検証する。
  渡したファイルは `<out>/feedback/<NAME>/<lang>/round-<k>.txt` に残る。直ったかどうかは最後の検証の状態で決まる（直ったと言い張るだけでは `verified` にならない）。

## 出力

```
<out>/                         既定は .toride/runs/<時刻>/
  report.html                  1 枚の報告（プログラムごとの表・指摘・成果物へのリンク）
  migrate.result.json          PluginResult（指標・表・指摘）
  migrate.json                 すべての詳細（設定・使ったツール・方式ごとの件数・カバレッジ・SAST 差分・直しの履歴）
  migrated/<NAME>/<lang>/      移行後のコード（no-reference のものは未検証）
  counterexamples/<NAME>/<lang>/
      <id>.json                反例（契約 2 の JSON。最小化できたものは最小化後、元は <id>.orig.json）
      README.txt               読める形の反例（入力・期待・実際・最初に違う場所）
  feedback/<NAME>/<lang>/round-<k>.txt    external の直しで渡した反例
```

- 指標：`programs` `verified` `different` `unsupported` `build_failed` `translate_failed` `no_reference` `not_compared` `internal_error`
  `cases_compared` `cobol_line_coverage_mean_percent` `sast_introduced` `wall_seconds`。
- 表の「COBOL 行カバレッジ %」は、生成した全入力（サンプル＋ 3 方式）が元の COBOL の実行可能な行のうち何 % を通ったか（gcov。無ければ通った行数だけ）。
- 反例の再現：`toride verify --cobol 元.cob --java 直した翻訳/ --cases <out>/counterexamples/<NAME>/java --budget 0`。

## 分かっている限界

- 差分テストの限界は docs/DIFFTEST.md のとおり（証明ではない・入力仕様は近似・非決定的な入力は対象外）。
- 1 プログラム = 1 ソースファイル。`COPY` や `CALL` でつながった複数ファイルのプログラムは扱えない（rule では `unsupported` になる）。
- `--program-timeout` は目安（入力の区切りで確かめる）。外部コマンドと各入力には個別の制限時間がある。
- `--jobs` はスレッドで並べる。カバレッジ計測は 1 プログラムの中では直列。
