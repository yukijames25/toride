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
