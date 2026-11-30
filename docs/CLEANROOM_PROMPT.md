# 書き直しを始めるときに貼る文（新しいクラウドのセッション用）

**前のクラウドのセッション（toride 9時間開発）には頼まない。** そのセッションは libcob のソースを読んでいるので、
クリーンルームの書き直し役になれない。claude.ai/code で `yukijames25/toride` を選び、**新しいセッション**で下の枠を貼る。

```
toride の Java 実行時ライブラリ toride/migrate/runtime/java/TorideRt.java を、クリーンルームで書き直して MIT に戻す。
これはオーナーが比べて決めた方針（docs/DECISIONS.md）。

1. ブランチ build/9h から作業ブランチ cleanroom/toride-rt を作る。
2. まず docs/CLEANROOM_SPEC.md を読み、「見てはいけないもの」を守る。
   - GnuCOBOL / libcob のソースは、取得も閲覧もしない（Web 上のソース表示も含む）。
   - いまの TorideRt.java の本文と、その git の履歴・差分は見ない。docs/BACKEND_JAVA.md の「Runtime」の節も読まない。
   - 見てよいのは、CLEANROOM_SPEC.md の外側の取り決め、COBOL の規格、GnuCOBOL の利用者向けマニュアル、
     cobc で作ったプログラムを動かした結果、toride_rt.py（Python 版）、gen.py、テストと eval。
3. GnuCOBOL（cobc）と JDK はこのクラウド環境の中に入れてよい（バイナリのパッケージで。ソースは見ない）。
4. 新しい TorideRt.java を MIT の表示で書き、CLEANROOM_SPEC.md の「終わりの条件」1〜4 を満たす。
   全テストと、cobc と比べる差分テスト（tests/migrate/backend_java）が通るまで直す。
5. 指標 1・4 を測り直し、元の結果と同じか違いを docs/RESULTS.md に書く。数字は実測だけ。
6. cleanroom/toride-rt を push し、build/9h へのプルリクエストを作る（main には直接 push しない。リポジトリは非公開のまま）。
7. 書き直した人（このセッション）が「見てはいけないもの」を見ていないことを、docs/LOG.md とプルリクエストの説明に書く。
返信は不要。迷ったら docs/DECISIONS.md と CLEANROOM_SPEC.md を優先する。
```
