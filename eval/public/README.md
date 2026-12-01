# eval/public — 第三者の公開コーパス（GnuCOBOL 3.1.2 のテストスイート）

toride の評価は公開データだけで行う（REQUIREMENTS.md）。自作のコーパス（eval/corpus）に加えて、
第三者が書いた公開の COBOL プログラムとして、GnuCOBOL 3.1.2 に付いているテストスイート
（`tests/testsuite.src/*.at`）から、移行検証に使えるものを取り出して使う。

## ライセンス

テスト本文は GnuCOBOL の一部で GPL（3 以降）。toride は MIT なので、**本文はこのリポジトリに入れない**。
コミットするのは、取り出すスクリプトと、名前・ハッシュだけの一覧。本文は実行時に取得して、
git 管理外の `eval/public/.cache/` に展開する。

| ファイル | 中身 |
|---|---|
| `fetch_gnucobol_tests.py` | 取得（SHA-256 を固定して確認）→ 抽出 → 選別 → 一覧の作成 |
| `gnucobol_manifest.json` | 選んだケースの一覧（スイート、名前、prog.cob の SHA-256、行数、使っている文、タグ、`in_subset_guess`）と、外した理由ごとの件数 |
| `fetch_nist.sh` | NIST スイートの置き場所の案内だけ（下記） |
| `.cache/` | 展開先。git 管理外 |

## 取り出し方

```sh
python eval/public/fetch_gnucobol_tests.py            # Ubuntu のミラーから tarball を取得して全部やる
python eval/public/fetch_gnucobol_tests.py --tarball /opt/nist/gnucobol3_3.1.2.orig.tar.xz
python eval/public/fetch_gnucobol_tests.py --srcdir /opt/nist/gnucobol-3.1.2
python eval/public/fetch_gnucobol_tests.py --srcdir /opt/nist/gnucobol-3.1.2 --verify   # 自己検査
python eval/public/fetch_gnucobol_tests.py --extract-only   # cobc なしで抽出だけ
```

- 展開先: `.cache/gnucobol-tests/<スイート>/<nnn>-<名前>/` に `prog.cob`（ほかのデータファイルがあればそれも）、
  `expected.stdout`、`meta.json`（AT_SETUP の名前、元の .at と行、テストの翻訳オプション、期待する終了コード、選別の結果と理由）
- `--verify` は一覧を書き換えず、抽出と実機での確認をやり直して、コミット済みの一覧と一致するかを見る。
  一致すれば `VERIFY OK extracted=… selected=… rejected=… in_subset_guess=…` と出して 0 で終わる
- 選別には cobc 3.1.2 が要る。標準ライブラリだけで動く

## 選別の条件

1. COBOL ソースが 1 本だけで、ほかのデータファイルや C ソースがない
2. テストが `$COMPILE [-free] prog.cob` → `./prog` の 1 回ずつで、`-std=` や `-f…` の指定がない
3. この機械の `cobc -x`（自由形式なら `-free`）で翻訳でき、空の標準入力で 5 秒以内に終わり、
   終了コードと標準出力がテストの期待と完全に一致する。別の空ディレクトリで 2 回動かして同じ結果になる
4. CALL、SORT / MERGE、SCREEN、REPORT、索引・相対ファイル、ACCEPT … FROM、環境変数、
   時刻・ロケール・乱数に依存する組込み関数を使っていない（字面で判定。疑わしければ外す）

テスト本来の翻訳は `-debug -Wall` 付きだが、ここでは素の `cobc -x` を基準にする。
実行時検査（添字の範囲など）に頼るテストは、期待と合わなくなるので 3. で外れる。

## この機械での件数（2026-11-30、cobc (GnuCOBOL) 3.1.2.0）

対象は `run_*.at` と `data_*.at` の 17 本。

| | 件数 |
|---|---|
| 抽出したケース | 693 |
| 選んだケース | 253（固定形式 251、自由形式 2。合計 8,529 行） |
| うち `in_subset_guess` が真 | 76 |
| 外したケース | 440 |

外した理由（最初に当たった理由で数えたもの。全理由の延べ件数は一覧の `rejected_reason_occurrences`）:

| 理由 | 件数 |
|---|---|
| COBOL ソースが複数 | 73 |
| ほかのデータファイル・C ソースがある | 61 |
| 手動の画面テスト | 44 |
| 特別な翻訳オプション | 40 |
| CALL を使う | 39 |
| 時刻・ロケール・乱数 | 27 |
| 索引・相対ファイル | 25 |
| コマンドに環境変数の指定 | 24 |
| ほかのコマンドを使う（diff、cat など） | 24 |
| 失敗が期待されているテスト（XFAIL） | 22 |
| 翻訳が複数回 | 12 |
| REPORT WRITER | 11 |
| COBOL ソースがない | 9 |
| 終了コードが期待と違う（素の cobc -x では） | 7 |
| 翻訳コマンドが素直な形でない | 4 |
| 標準出力が期待と違う（素の cobc -x では） | 4 |
| ACCEPT … FROM | 4 |
| SORT | 4 |
| 実行がない | 3 |
| 実行が複数回 | 2 |
| 期待する標準出力が文字で書かれていない | 1 |

`in_subset_guess` は、docs/COBOL_SUBSET.md の範囲に収まっていそうかを字面だけで見た目安。
cobc の予約語のうち範囲表にない語が 1 つでもあれば偽にする（保守的。偽の理由は `out_of_subset_why`）。
真でも変換器が通るとは限らないし、偽でも通るものはある。

## 読み取りの注意

- .at は m4（autotest）の書式。`[ ]` の入れ子、`[[ ]]`、quadrigraph（`@<:@` `@:>@` `@%:@` など）、
  引用外の `dnl` と `#` 注釈は扱う。m4 のマクロ展開そのものはしない
  （本文に `dnl` / `m4_…` / `AT_…` / `AS_…` という語があるケースは安全のため外す。今回は 0 件）
- AT_DATA の本文は `[` の直後の改行から始まるので、`prog.cob` の 1 行目は空行になる（autotest が作るファイルと同じ）
- 読み取りを誤っていれば 3. の実機確認で期待と合わなくなって外れるので、選んだ 253 件は読み取りも確かめられている

## NIST COBOL-85 スイートが無い理由と、後から足す方法

計画（docs/PLAN.md）では NIST COBOL-85 スイートを使う予定だったが、`newcob.val` は GnuCOBOL の tarball に
入っておらず、配布元はこの作業環境のネットワーク規則で遮断されていた（docs/LOG.md）。規則を回避しては取っていない。

足すときは、取得できる環境で `newcob.val` を `eval/public/.cache/nist/newcob.val` に置く。
`sh eval/public/fetch_nist.sh` は置けたかを確かめるだけで、抽出と選別はまだ作っていない。
