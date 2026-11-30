# eval — 評価の再現手順

手順そのものは `PROTOCOL.md`（測る前に固定）。ここは「どのコマンドがどの数字を出すか」だけを書く。
数字はすべて `eval/results/*.json` に入り、`SUMMARY.md` はそこから自動で作る（手で書いた数字はない）。

## 必要なもの
Python 3.10 以上、`cobc`（GnuCOBOL 3.1.2）、`gcc`/`gcov`、Java を測るなら `javac`/`java`、指標 3 には `bandit`・`semgrep`（無ければ「スキップ」と記録される）。ネットワークは使わない。

## 全部まとめて
```sh
sh eval/scripts/run_all.sh dev        # 開発用。何度流してもよい
sh eval/scripts/run_all.sh heldout    # 変換器を凍結（タグ freeze-v1）してから 1 回だけ
```
ログは `eval/results/logs/`。`JOBS=3`（既定）、`SKIP_PUBLIC=1` で gnucobol を省略、指標 2 は既定で種 1 つ。`SEEDS=20261201,1,2` で種を変えた 3 回（任意、時間は約 3 倍）。
目安（4 コア・`JOBS=3`）: 指標 1 が 4 通りで 15〜20 分、指標 3 と gnucobol が数分、指標 2 が 40〜50 分（Python 版の実行が 1 件 20 ms ほどかかるため）。

## 1 つずつ
| 数字 | コマンド |
|---|---|
| 指標 1（確かめられた本数 / 全本数、H、ケース一致率） | `python eval/scripts/metric1_equivalence.py --set dev --arm toride-rule --lang python --jobs 3 --out eval/results/m1-dev-toride-rule-python.json`（`--arm baseline`、`--lang java`、`--arm <翻訳の入ったディレクトリ>` も同じ） |
| 指標 1 の副次（gnucobol 253 本） | `python eval/scripts/metric1_public.py --lang python --jobs 3 --out eval/results/public-python.json` |
| 指標 2（検出率） | `python eval/scripts/metric2_mutation.py --set dev --in eval/results/m1-dev-toride-rule-python.json --jobs 3 --out eval/results/m2-dev.json`（`--seeds 20261201,1,2` で 3 回） |
| 指標 3（SAST 差分） | `python eval/scripts/metric3_sast.py --set dev --arm toride-rule --lang python --jobs 3 --out eval/results/m3-dev-toride-rule-python.json` |
| 表 | `python eval/scripts/summarize.py eval/results/*.json` → `eval/results/SUMMARY.md` |

既定値が PROTOCOL の値（種 20261201、予算 1000、mutant 30 個、予算 100・300・1000）。`--budget`・`--programs`・`--limit`・`--k` などで変えた実行は JSON に `protocol_conformant: false` と理由が入り、表では **SMOKE** と出る（結果として使わない）。

## 決めごと（スクリプトの中身）
- **入力は全部の腕・言語で同じ**。作った入力と元 COBOL の実行結果は `eval/.cache/cases/<set>/<NAME>/<方式>-<予算>-<種>.jsonl`（＋ `.ref.jsonl.gz`、`.meta.json`）に置き、使い回す。COBOL ソース・サンプル・difftest のコードが変わると作り直す。腕のあいだでスイートのハッシュが一致しているかは `SUMMARY.md` に出る。
- **指標 1**: 変換・ビルドに成功し、V の比較対象が 1 件以上で、差が 0 件なら「確かめられた」。未対応・ビルド失敗は分母に残る。元が異常終了・時間切れのケースは比較から外して件数だけ記録。
- **指標 2**: 予算 b のスイートは、予算最大（1000）で作った列の先頭 b 件（予算が入れ子になる）。併用は 3 方式の先頭 b/3 件ずつ。検出 = 1 件でも元と違う。生成・import できない mutant（stillborn）だけ分母から除く。未検出は分母に残し、一覧を出す。mutant は種 20261201 で選んだものを固定し、`--seeds` では入力の種だけ変える。
- **指標 3**: 重大度 low 以上、分類単位の差分。toride-rule では同梱の実行時ライブラリ（`toride_rt.py` / `TorideRt.java`）も検査するが、プログラムごとのコードとは別枠で数える。移行できなかったプログラムは「0 件」に数えない。
- 「確かめられた」「0 件」は、試した入力・動いた検査の範囲での話で、証明ではない。

## そのほか
- コーパス: `corpus/`（dev・heldout）、AI そのままの翻訳: `baseline/`、第三者コーパスの取得: `public/`。
- 指標 4（1 コマンド）はここでは測らない。`toride migrate <dir>` を実行して所要時間を記録する。
- テスト: `python -m pytest tests/eval`。
