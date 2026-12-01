# 書き直しを始めるときに貼る文（新しいクラウドのセッション用・2 回目）

**これまでのクラウドのセッション（「toride 9時間開発」「TorideRt.java クリーンルーム書き直し」）には頼まない。**
どちらも元の実行時ライブラリか libcob の内容を読んでいる。claude.ai/code で `yukijames25/toride`（ブランチは `build/9h`）を選び、
**新しいセッション**で下の枠を貼る。

```
toride の実行時ライブラリ 2 つ（Java: toride/migrate/runtime/java/TorideRt.java、Python: toride/migrate/runtime/python/toride_rt.py）を、
クリーンルームで書き直して MIT に戻す。これはオーナーが比べて決めた方針（docs/DECISIONS.md の 2026-12-01・2 回目）。

1. ブランチ build/9h から作業ブランチ cleanroom/runtimes-v2 を作る。
2. 最初に docs/CLEANROOM_SPEC.md を読み、「見てはいけないもの」を必ず守る。特に:
   - GnuCOBOL / libcob のソースは、取得も閲覧もしない（パッケージのヘッダ、Web 上のソース表示も含む）。
   - TorideRt.java と toride_rt.py の本文は、どの版も見ない（build/9h・main・ブランチ cleanroom/toride-rt・プルリクエスト #2）。
     作業ブランチを作ったらすぐ、この 2 ファイルを作業ツリーから消してから始める。git の履歴・差分でも見ない。
   - ブランチ cleanroom/toride-rt とプルリクエスト #2 の中身は見ない。
   - docs/BACKEND_JAVA.md・docs/BACKEND_PYTHON.md の実行時ライブラリの節（Runtime / Runtime design / Known deviations）は読まない。
3. 見てよいのは、CLEANROOM_SPEC.md の外側の取り決め（Java と Python の公開の名前・引数・定数）、COBOL の規格、
   GnuCOBOL の利用者向けマニュアル、cobc で作ったプログラムを動かした結果、gen.py（Java・Python）、テストと eval。
4. GnuCOBOL（cobc）と JDK はこのクラウド環境の中に入れてよい（バイナリのパッケージで。ソースもヘッダも見ない）。
5. 新しい 2 ファイルを MIT の表示で書き、CLEANROOM_SPEC.md の「終わりの条件」1〜4 を満たす。
   全テストと、cobc と比べる差分テスト（tests/migrate/backend_java・backend_python）が通るまで直す。
6. 指標 1・4 を測り直し（Python と Java）、元の結果と同じか違いを docs/RESULTS.md に書く。数字は実測だけ。
7. cleanroom/runtimes-v2 を push し、build/9h へのプルリクエストを作る（main には直接 push しない。リポジトリは非公開のまま）。
8. 「見てはいけないもの」を見ていないことを、docs/LOG.md とプルリクエストの説明に書く。
   もし途中で見てはいけないものを見てしまったら、隠さずにそこで止めて、何を見たかを書いて知らせる。
返信は不要。迷ったら docs/DECISIONS.md と CLEANROOM_SPEC.md を優先する。
```
