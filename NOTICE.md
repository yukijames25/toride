# ライセンスについて

toride は **MIT**（[LICENSE](LICENSE)）。ただし次の 1 ファイルだけは例外で、**LGPL-3.0-or-later**。

| ファイル | ライセンス | 理由 |
|---|---|---|
| `toride/migrate/runtime/java/TorideRt.java` | LGPL-3.0-or-later（[LICENSES/LGPL-3.0-or-later.txt](LICENSES/LGPL-3.0-or-later.txt)、[LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt)） | GnuCOBOL 3.1.2 の実行時ライブラリ libcob（LGPL-3.0-or-later）の処理を読んで、関数単位で Java に移植したため（派生物にあたる） |

- このファイルは、toride が作る Java のプログラムの隣にコピーされる。ファイルの先頭にライセンスと元の著作権の表示があるので、
  変換した結果を配るときも、その表示を消さずに一緒に配ること。
- Python の実行時ライブラリ（`toride_rt.py`）は cobc の動作の観測から作ったもので、MIT のまま。
- `eval/public/` が取得する GnuCOBOL のテスト（GPL）はリポジトリに含めていない（取得スクリプトとハッシュの一覧だけ）。

## 今後
オーナーの決定（[docs/DECISIONS.md](docs/DECISIONS.md)）により、`TorideRt.java` は libcob のソースを見ずに、COBOL の規格と
cobc の観測だけから書き直す（クリーンルーム）。差分テストで元と同じ動作を確かめられたら、このファイルも MIT に戻す。
