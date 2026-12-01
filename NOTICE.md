# ライセンスについて

toride は **MIT**（[LICENSE](LICENSE)）。ただし次の 2 ファイル（実行時ライブラリ）だけは例外で、**LGPL-3.0-or-later**。
ライセンス文: [LICENSES/LGPL-3.0-or-later.txt](LICENSES/LGPL-3.0-or-later.txt)、[LICENSES/GPL-3.0-or-later.txt](LICENSES/GPL-3.0-or-later.txt)

| ファイル | 理由 |
|---|---|
| `toride/migrate/runtime/java/TorideRt.java` | GnuCOBOL 3.1.2 の実行時ライブラリ libcob（LGPL-3.0-or-later）の処理を読んで、関数単位で Java に移植したため |
| `toride/migrate/runtime/python/toride_rt.py` | MOVE（cob_move 系）・STRING / UNSTRING / INSPECT（strings.c）・小数の計算（cob_decimal）を libcob から移植したため（[docs/BACKEND_PYTHON.md](docs/BACKEND_PYTHON.md)）。以前この文書で「cobc の観測から作ったので MIT」と書いたのは誤りだった |

- どちらも、toride が作るプログラムの隣にコピーされる。ファイルの先頭にライセンスと元の著作権の表示があるので、
  変換した結果を配るときも、その表示を消さずに一緒に配ること。
- `eval/public/` が取得する GnuCOBOL のテスト（GPL）はリポジトリに含めていない（取得スクリプトとハッシュの一覧だけ）。

## 今後
オーナーの決定（[docs/DECISIONS.md](docs/DECISIONS.md)）により、2 つの実行時ライブラリを、libcob も今の 2 ファイルも見ない
新しい担当が、COBOL の規格と cobc の観測だけから書き直す（[docs/CLEANROOM_SPEC.md](docs/CLEANROOM_SPEC.md)）。
差分テストで元と同じ動作を確かめられたら、2 ファイルとも MIT に戻す。それまでは toride を公開しない。
