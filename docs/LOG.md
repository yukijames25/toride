# 作業ログ（時刻は UTC）

- 15:13 開始。REQUIREMENTS.md / PLAN.md を読んだ。
  - 依頼文の A〜D の説明（C=テストアプリ、B=レガシー刷新…）は REQUIREMENTS.md の定義（C=レガシー移行と検証、D=自分のアプリへの攻撃テスト、A=個人の点検、B=ラボの土台）と食い違う。
    「迷ったら REQUIREMENTS.md」に従い、文字は REQUIREMENTS.md の定義で読む。順番（C → 評価 → B → D → A）は PLAN.md と同じ。
  - ブランチ: システム既定は claude/epic-bohr-bauc8f だが、依頼どおり build/9h を使う。
- 15:16 gnucobol4（4.0-early-dev）は不安定版なので外し、gnucobol3（3.1.2）を入れた。bandit 1.9.4 / semgrep 1.187.0 を pip で導入。
- 15:20 **NIST COBOL-85 スイートは取得できず**。GnuCOBOL の tarball には newcob.val が入っておらず（別途ダウンロードが必要）、配布元（itl.nist.gov / gnucobol.sourceforge.io）はこの環境のネットワーク規則で遮断。
  代わりの公開データとして、GnuCOBOL 3.1.2 の tarball（Ubuntu ミラーから取得可）に入っている GnuCOBOL 自身のテストスイートを使う。semgrep.dev も遮断のため、semgrep はローカルルールのみ。
- 15:35 骨組み（CLI・結果形式）と設計の契約（DESIGN.md / COBOL_SUBSET.md）を作成。
