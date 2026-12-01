# 作業ログ（時刻は UTC）

- 15:13 開始。REQUIREMENTS.md / PLAN.md を読んだ。
  - 依頼文の A〜D の説明（C=テストアプリ、B=レガシー刷新…）は REQUIREMENTS.md の定義（C=レガシー移行と検証、D=自分のアプリへの攻撃テスト、A=個人の点検、B=ラボの土台）と食い違う。
    「迷ったら REQUIREMENTS.md」に従い、文字は REQUIREMENTS.md の定義で読む。順番（C → 評価 → B → D → A）は PLAN.md と同じ。
  - ブランチ: システム既定は claude/epic-bohr-bauc8f だが、依頼どおり build/9h を使う。
- 15:16 gnucobol4（4.0-early-dev）は不安定版なので外し、gnucobol3（3.1.2）を入れた。bandit 1.9.4 / semgrep 1.187.0 を pip で導入。
- 15:20 **NIST COBOL-85 スイートは取得できず**。GnuCOBOL の tarball には newcob.val が入っておらず（別途ダウンロードが必要）、配布元（itl.nist.gov / gnucobol.sourceforge.io）はこの環境のネットワーク規則で遮断。
  代わりの公開データとして、GnuCOBOL 3.1.2 の tarball（Ubuntu ミラーから取得可）に入っている GnuCOBOL 自身のテストスイートを使う。semgrep.dev も遮断のため、semgrep はローカルルールのみ。
- 15:35 骨組み（CLI・結果形式）と設計の契約（DESIGN.md / COBOL_SUBSET.md）を作成。
- 15:36 A（shield）・HTML 報告・D（attack）が完成（テスト 227 件 / 46 件合格）。公開コーパス抽出（GnuCOBOL 同梱テスト 693 件中 253 件採用）。
- 15:40 dev コーパス 12 本・フロントエンド（COBOL → IR、テスト 100 件）完成。Python / Java バックエンドとベースライン翻訳を開始。
  - 注意: フロントエンドの担当が最後に heldout の 12 本も「構文解析だけ」通した（直しは無し）。heldout は構文解析の確認にだけ触れており、変換器の実装は見ていない。バックエンド担当には heldout を読まない・動かさないよう指示。
  - heldout のファイルは途中経過のチェックポイントで git には入っているが、凍結前に流さない。
- 15:50 heldout コーパス 12 本完成。
- 15:55 ベースライン翻訳 48 本（24 プログラム × Python / Java）完成。全担当が「実行・コンパイルなし」を申告。SAST 差分（テスト 133 件）完成。
- 16:07 Java バックエンド完成（dev 49/49 ケース一致、ゴミ入力 各 300 件一致、と担当が報告）。
  - **注意**: Java 実行時ライブラリは libcob（LGPL）のソースを読んで移植したと担当が報告。ライセンスの扱いは NOTICE.md に記録（オーナー判断）。
  - 上の時刻のうち 15:36〜15:50 の行は目安。正確な時刻は git のコミット時刻を参照。
- 16:12 差分テスト基盤完成（テスト 103 件、gcov によるカバレッジ計測）。評価手順 eval/PROTOCOL.md を測る前に固定。mutation・1 コマンド化・評価スクリプトの担当を開始。
- 16:2x **使用量の上限に達して中断**。Python バックエンド・mutation・1 コマンド化・評価スクリプトの 4 担当が途中で止まった。
- 20:41 上限がリセットされ再開（約 4 時間 15 分の空白）。4 担当を中断した所から続行させた。残りは約 3.5 時間。
- 20:43 Python バックエンド完成（テスト 113 件）。変換器を凍結（タグ freeze-v1）。
- 20:50 フロントエンドの誤訳を発見: `FUNCTION MIN(N, U3, -1.5)` の符号付き引数を引き算として読んでいた。最初の直し（符号付き式の引数を全部断る）は dev の DATECHK を「未対応」にしてしまったので取り消し、cobc と同じ読み方（カンマか空白の直後で数字に付いた符号は別の引数）に直した。heldout を一度も流す前に freeze-v1 を付け直した（eval/FREEZE.md）。
- 21:01〜21:28 凍結した変換器で指標 1・3 と公開コーパスを計測（予算 1000、種 20261201）。結果ファイルの commit 欄に `+dirty` が付くのは、計測中にログファイルを書いていたため（コードの変更ではない）。
- 21:28 指標 2（mutation）の計測を開始（heldout → dev）。
- 21:35 探索的な「AI 翻訳 ＋ 検証で直すループ」の腕を計測（事前登録の外。eval/loop/README.md）。
- 21:43 安全性のレビューで D（attack）に指摘 5 件（所有の証明が弱い、IP 単位の許可が広い、POST への真偽 SQLi、本文の読み込み上限なし、DNS 参照）。全部直してテスト 117 件合格。
- 22:35 指標 2 heldout 完了（4,047 秒）。dev を続行。
- 23:27 指標 2 dev 完了（3,098 秒）。集計表を作り直した。
- 23:30 生成コードのコメントに入る名前の無害化（凍結後・動作に無関係）。全テスト 992 件、失敗なし（約 6 分）。
- 23:42 指標 4 を計測（dev 12 本 × 2 言語、3 分 54 秒）。RESULTS.md・REPORT.md を書いてプルリクエストを作成。

## 2026-12-01 実行時ライブラリ 2 つのクリーンルーム書き直し（ブランチ cleanroom/runtimes-v2）

新しいクラウドのセッション（docs/CLEANROOM_PROMPT.md の 2 回目の枠）。
- 03:2x build/9h（665a397）から cleanroom/runtimes-v2 を作り、すぐに `TorideRt.java`・`toride_rt.py` を中身を開かずに `git rm` した。
  最初はローカルの build/9h が 1 つ古かった（bb65b0d）ので、`git fetch` で最新に合わせ直してから同じ操作をした（ファイル名の一覧だけ確認、中身・差分は見ていない）。
- CLEANROOM_SPEC.md・DECISIONS.md を読み、gen.py（Java・Python）、tests/、eval/ のスクリプトを読んだ。
- GnuCOBOL 3.1.2（apt の `gnucobol` パッケージ）を入れた。依存で `libcob4-dev`（ヘッダ）も入ったが、cobc がコンパイルに使うだけで、ヘッダもソースも開いていない。JDK は最初から入っていた。
- 方法: 小さな COBOL の観測用プログラムを cobc で作って動かし（バイト値 256 通りの表、ランダム入力 2,400 件など）、出力から規則を決めて書いた。
  決めた規則と根拠になった観測は、2 ファイルのコメント（"observed"）に書いた。主なもの: 除算の桁数（被除数の小数桁 + 38 + …）、
  英数字→数値の MOVE（受け側の桁位置だけを検査する方式と、COMP/COMP-3 の厳しい方式）、編集（浮動記号の置き場所、左端の符号・通貨記号が 1 桁多く読む挙動、末尾の符号は 1 桁下まで見る）、
  不正な数字バイトの読み方（演算・比較・表示・MOVE でそれぞれ違う）、DISPLAY の表示形式、LINE SEQUENTIAL の CR の扱い、ACCEPT。
- 04:00 Python 版を先に書き、Python の全テストが通ってからコミット。同じ規則で Java 版を書いた（`javap -public -constants` の出力が仕様と完全に一致）。
- 全テスト `python -m pytest`: 失敗なし（件数は下の最後の行）。cobc と比べる差分テスト（tests/migrate/backend_java・backend_python、不正入力の頑健性テストを含む）も全部通った。
- 指標 1（dev・heldout × Python・Java）と指標 4 を測り直した。結果は元と同じ（docs/RESULTS.md、eval/results/cleanroom-v2/）。
- NOTICE.md・README.md・pyproject.toml を MIT だけに戻し、LICENSES/ を外した。DECISIONS.md に「書き直し完了」、eval/FREEZE.md に凍結後の変更を記録。

### 「見てはいけないもの」を見ていないことの申告
- GnuCOBOL / libcob のソース（`*.c` `*.h`、配布物、パッケージのヘッダ、Web 上のソース表示）: 取得も閲覧もしていない。Web 検索もしていない。
- `TorideRt.java`・`toride_rt.py` の本文（build/9h・main・cleanroom/toride-rt・PR #2 のどの版も）とその git の履歴・差分: 見ていない。
  git で使ったのは `status`・`log --oneline`・`diff --name-status`（ファイル名のみ）・`rm`・`reset`・`commit`・`push` だけ。
- ブランチ cleanroom/toride-rt とプルリクエスト #2 の中身: 見ていない（`git ls-remote` に名前が出ただけ）。
- `docs/BACKEND_JAVA.md`・`docs/BACKEND_PYTHON.md`: どの節も開いていない（grep の対象からも外した）。
- 判断をオーナーに委ねたい点（禁止の一覧には入っていないが、念のため申告）: `toride/migrate/mutation/rtmutants.py` を読んだ。
  mutation テストが実行時ライブラリの関数を差し替えるためのパッチ（数行ずつ 3 つ）で、元の `toride_rt.py` の一部（LINE SEQUENTIAL の WRITE、
  `store`・`_put_alnum` の呼び方）に似せて書かれている可能性がある。ここから使ったのは、テストが前提にしている内部の名前と属性
  （`store`・`_put_alnum`・`p10`・`Dec.v`/`Dec.s`・`LineFile.fh`/`mode`/`_done`）だけで、処理の中身は cobc の観測から書いた。
- 05:2x 最後の全テスト: 992 件を収集、失敗 0（3 件は環境の条件でスキップ、終了コード 0、約 5 分半）。
