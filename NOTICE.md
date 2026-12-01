# ライセンスについて

toride は全体が **MIT**（[LICENSE](LICENSE)）。実行時ライブラリ 2 つ
（`toride/migrate/runtime/java/TorideRt.java`、`toride/migrate/runtime/python/toride_rt.py`）も MIT。

- この 2 ファイルは、以前は GnuCOBOL の実行時ライブラリ libcob（LGPL-3.0-or-later）から移植した版で、当面 LGPL として扱っていた。
  オーナーの決定（[docs/DECISIONS.md](docs/DECISIONS.md)）に従い、libcob のソースも以前の 2 ファイルのどの版も見ない担当が、
  COBOL の規格・GnuCOBOL の利用者向けマニュアル・cobc で作ったプログラムを動かした結果（観測）だけから書き直した
  （取り決めは [docs/CLEANROOM_SPEC.md](docs/CLEANROOM_SPEC.md)、作業の記録は [docs/LOG.md](docs/LOG.md)）。
  そのため LGPL の例外はなくなった。
- 2 ファイルは toride が作るプログラムの隣にコピーされる。ファイルの先頭に MIT の表示（`SPDX-License-Identifier: MIT`）がある。
- `eval/public/` が取得する GnuCOBOL のテスト（GPL）はリポジトリに含めていない（取得スクリプトとハッシュの一覧だけ）。
- 法的な助言を受けた判断ではない。商用で使う段階では専門家に確かめる。
