# 変換器の凍結

- タグ `freeze-v1` = コミット f59611567875c0fcb84c112efc9eba6410f554b9（2026-11-30T20:50Z）。最初の凍結（72f9cdd の直前）は関数引数の符号の扱いで dev の DATECHK を誤って「未対応」にしたため、heldout を流す前に付け直した。
- この時点の `toride/migrate/cobol`・`backends`・`runtime` で heldout を初めて流す。
- この時点までに heldout に触れたのは: コーパスを書いた担当、ベースライン翻訳の担当（COBOL ソースのみ）、フロントエンド担当による構文解析だけの確認（修正なし）。バックエンド・実行時ライブラリの担当は読んでいない（指示による）。
- 凍結後に変換器を直した場合は、RESULTS.md に「凍結時点」と「修正後」を分けて書く。

## 凍結後の変更（計測が全部終わった後）

- 生成コードのコメント・docstring に入れるプログラム名とファイル名を無害化（英数字と `_.-` 以外を `_` に）。生成されるコードの動作は変わらない。指標 1〜3 と公開コーパスの計測は全部この変更の前のコードで行った。指標 4 の時間計測と最後の全テスト（992 件）はこの変更の後。
- 2026-12-01: `toride/migrate/runtime/java/TorideRt.java` の先頭に LGPL-3.0-or-later のライセンス表示（コメントだけ）を追加（オーナーの決定、docs/DECISIONS.md）。生成されるコード・動作は変わらない。
- 2026-12-01: `toride/migrate/runtime/python/toride_rt.py` の先頭に LGPL-3.0-or-later のライセンス表示（コメントだけ）を追加（オーナーの決定）。動作は変わらない。
- 2026-12-01: 実行時ライブラリ 2 つ（`TorideRt.java`・`toride_rt.py`）を、クリーンルームで書き直した MIT 版に置き換えた（docs/CLEANROOM_SPEC.md、docs/DECISIONS.md）。中身が全部入れ替わったので、指標 1・4 を測り直した（結果は `eval/results/cleanroom-v2/` と docs/RESULTS.md）。それより前の結果ファイルは元の実行時ライブラリでの数字。
- 2026-12-01: `toride/migrate/backends/java/gen.py` の `jstr()` を修正（**変換器の変更**）。COBOL の定数に含まれる 0x0A・0x0D を、unicode エスケープ（`\u000a`・`\u000d`）ではなく `\n`・`\r` で書き出す。javac は unicode エスケープを字句解析の前に展開するので、以前は X'0A'・X'0D' を含む 16 進定数があると、生成した `Main.java` が「unclosed string literal」でコンパイルできなかった（ビルド失敗であって、誤った結果になったことはない）。この 2 バイトを含まない定数については、生成されるコードは一字も変わらない。指標の測り直しはしていない。テスト: `tests/migrate/backend_java/test_literal_escapes.py`（全 256 バイト値を cobc と比較）。
