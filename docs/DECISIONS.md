# オーナーの決定

設計・方針のうち、オーナー（yukijames25）が自分で決めたこと。AI が作った案や比較はあっても、選んだのはオーナー。

## 2026-12-01 Java 実行時ライブラリ（TorideRt.java）のライセンス

**決定: 当面はこのファイルだけ LGPL-3.0-or-later として配り、libcob を見ずに仕様と観測から書き直して、MIT に戻す。**

オーナーが次の 3 案を比べて決めた。

| 案 | よい点 | 困る点 |
|---|---|---|
| MIT のまま | 手間がない | libcob の派生物を MIT として配ることになり、ライセンス違反のおそれ。選ばない |
| このファイルだけ LGPL | いますぐ正しい状態になる | 変換した Java のプログラムすべてに LGPL のファイルが付く。LGPL を避ける会社では使いにくい |
| 書き直して MIT に戻す | 全部 MIT になり、誰でも使いやすい（Star・利用の広がりに有利） | 時間がかかる。書き直しで動作が変わるおそれ（→ cobc と比べる差分テストで確かめられる） |

決めた理由（オーナー）:
- 公開して広く使ってもらうには、最終的に全部 MIT がよい。
- ただ、書き直しが終わるまで待たずに公開できるよう、先にこのファイルだけ LGPL にして正しい状態にしておく。
- toride には cobc と出力を突き合わせる差分テストがあるので、書き直しても同じ動作かを確かめられる。

進め方:
1. いまのコミットで `TorideRt.java` に LGPL の表示を付け、ライセンス文を `LICENSES/` に置いた（このファイルは MIT の対象外）。
2. 書き直しは、libcob のソースも、いまの `TorideRt.java` の中身も見ない別の作業者（別のセッション）が、
   [docs/CLEANROOM_SPEC.md](CLEANROOM_SPEC.md) の外側の取り決め（関数の名前と引数・期待する動作）と、COBOL の規格・cobc の観測だけから行う。
3. 差分テスト（`tests/migrate/backend_java`、`eval` の指標 1・4）が通ったら、置き換えて MIT に戻し、ここに記録する。

（法的な助言を受けた判断ではない。商用で使う段階では専門家に確かめる。）

## 2026-12-01（2 回目）Python の実行時ライブラリ（toride_rt.py）も LGPL、2 つとも新しい担当が書き直す

**決定: `toride_rt.py` も当面 LGPL-3.0-or-later にし、Java・Python の 2 つの実行時ライブラリを、どちらも見ていない新しい担当が
クリーンルームで書き直して、MIT に戻す。それまで toride は公開しない。**

経緯:
- 1 回目の書き直し（プルリクエスト #2、ブランチ `cleanroom/toride-rt`）の担当が、`docs/BACKEND_PYTHON.md` に
  「MOVE は libcob の cob_move 系の移植」「STRING / UNSTRING / INSPECT は libcob の strings.c の移植」とあるのに気づいた。
  `CLEANROOM_SPEC.md` は `toride_rt.py` を「見てよい」に入れていた（仕様を書いた側＝AI の誤り。ファイル冒頭の
  「cobc の観測から作った」という説明だけを見て、BACKEND_PYTHON.md を確かめていなかった）。
- その担当は気づく前に `toride_rt.py` の 1〜950 行目を読んでいたので、#2 の `TorideRt.java` は「libcob を一切経由していない」とは言えない。
  そのため #2 は取り込まない（記録として残す）。

オーナーが比べた案:
| 案 | 判断 |
|---|---|
| #2 をそのまま取り込み、`toride_rt.py` だけ後で考える | 選ばない（#2 の一部が libcob 由来の可能性を残す） |
| **2 つとも当面 LGPL、2 つとも新しい担当が書き直す** | **選んだ**（いますぐ正しい表示になり、最終的に全部 MIT にできる） |

（法的な助言を受けた判断ではない。）

## 2026-12-01（3 回目）書き直し完了: 実行時ライブラリ 2 つを MIT に戻した

2 回目の決定どおり、`TorideRt.java` と `toride_rt.py` のどの版も、libcob のソースも見ていない新しい担当（別のセッション）が、
[CLEANROOM_SPEC.md](CLEANROOM_SPEC.md) の外側の取り決め・COBOL の規格・cobc で作った観測用プログラムの動作だけから 2 ファイルを書き直した
（ブランチ `cleanroom/runtimes-v2`）。

- 2 ファイルの先頭は `SPDX-License-Identifier: MIT`。`NOTICE.md`・`README.md`・`pyproject.toml` を MIT だけに戻し、`LICENSES/` を外した。
- 外側の取り決めは変えていない（`javap -public -constants` の出力が仕様と一致、Python の公開の名前と引数も一致。生成側 `gen.py` は直していない）。
- 全テストと cobc との差分テストが通り、指標 1・4 を測り直した（[RESULTS.md](RESULTS.md)）。作業の記録と「見てはいけないもの」を見ていないことの申告は [LOG.md](LOG.md)。
- `docs/BACKEND_JAVA.md`・`docs/BACKEND_PYTHON.md` の実行時ライブラリの節（Runtime など）は元の実装の説明のまま。書き直した担当は読めない取り決めなので、
  直すのは別の担当（または取り込み後のオーナー）に任せる。

（法的な助言を受けた判断ではない。）
