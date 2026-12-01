# toride（砦）

<p align="center"><img src="assets/hero.png" alt="toride — COBOL を Python / Java へ移し、元と同じ動作かを cobc で確かめる" width="100%"></p>

ローカルで動くセキュリティ・ラボ。古いシステムを新しい言語へ移し、**元と同じ動作かを自動で確かめる**ことを中核に、自分のアプリへの攻撃テストと、個人の点検を 1 つの CLI に並べたもの。

- コードもデータも外に出さない（ネットワーク送信なし。外部の AI は、利用者が明示したコマンドだけ・既定はオフ）
- 無料で動く（本体は Python の標準ライブラリだけ。有料 API は不要）
- 攻撃には使えない（攻撃テストの対象は自分のマシンの中だけ。コードで強制しテストで確かめている）

要件は [REQUIREMENTS.md](REQUIREMENTS.md)、測った数字は [docs/RESULTS.md](docs/RESULTS.md)、作業のまとめは [docs/REPORT.md](docs/REPORT.md)。

> 言えること・言えないこと: toride が出すのは「試した入力では差が無かった」「既知のパターンでは見つからなかった」まで。
> 「同じだと証明した」「脆弱性ゼロ」とは言わない。

## 入れ方
```bash
pip install -e .            # Python 3.10 以上
```
あると使うもの（無くても動くが、その部分は「確かめられなかった」と表示される）:
GnuCOBOL（`cobc`、元プログラムを動かす正解役）、JDK 17 以上（Java へ移す場合）、gcc/gcov（カバレッジ）、bandit・semgrep（SAST）。

## 使い方
```bash
toride lab                                  # プラグインの一覧
```

### C: レガシー移行と検証（中核）
```bash
toride migrate path/to/cobol-project        # 変換 → 差分テスト → SAST 差分 → HTML 報告 まで 1 コマンド
toride migrate eval/corpus/dev --lang both --budget 300
toride verify --cobol X.cob --python x.py   # 手元の翻訳（人や他ツール製）を検証だけする
```
- 変換: COBOL（[対応範囲](docs/COBOL_SUBSET.md)）→ Python / Java。固定小数点・COMP-3・ROUNDED・桁あふれ・PIC の桁・バイト単位の文字（SJIS）を、元と同じに扱う実行時ライブラリつき。範囲外の構文は黙って誤訳せず「未対応」で止まる
- 検証: 元（`cobc` でコンパイル）と移行後を、ランダム / 境界値 / カバレッジ誘導の 3 通りで作った入力で実行し、標準出力・終了コード・出力ファイルをバイト単位で突き合わせる。差が出たら最小化した反例を保存
- SAST 差分: 元に無かった種類の検出が移行後に増えていないかを見る
- 結果: 既定で `.toride/runs/<時刻>/report.html`（1 枚・オフラインで読める）
詳しくは [docs/MIGRATE.md](docs/MIGRATE.md)、[docs/DIFFTEST.md](docs/DIFFTEST.md)、[docs/MUTATION.md](docs/MUTATION.md)、[docs/SAST.md](docs/SAST.md)。

### D: 自分のアプリへの攻撃テスト
```bash
toride attack --demo                        # 練習用アプリ（穴あり版と修正版）を立てて違いを見る
toride attack http://127.0.0.1:8000         # 自分のマシンで動かしているアプリを検査
```
SQL インジェクション・反射型 XSS・パストラバーサル・認可漏れ（IDOR）などの既知パターンを、壊さない最小の入力で試し、直し方を出す。
対象は loopback（127.0.0.0/8, ::1）だけで、外部ホストは接続前に拒否する。詳しくは [docs/ATTACK.md](docs/ATTACK.md)。

### A: 個人の点検
```bash
toride shield                               # 質問に番号で答える（パスワードやアドレスそのものは聞かない）
```
パスワードの使い回し・2 段階認証・端末の更新などを質問票で確かめ、優先順位つきの手順を出す。「漏洩したかもしれない」場合は最初の 24 時間の手順が先頭に出る。
完全にオフラインで、漏洩照会 API は使わない。詳しくは [docs/SHIELD.md](docs/SHIELD.md)。

## 評価（公開データだけ）
手順は測る前に固定した [eval/PROTOCOL.md](eval/PROTOCOL.md)、再現方法は [eval/README.md](eval/README.md)。
データは自作の業務風 COBOL 24 本（MIT、`eval/corpus`）と、GnuCOBOL 同梱テスト（取得スクリプトのみ同梱）。

## テスト
```bash
python -m pytest
```

## 文書
[設計の契約](docs/DESIGN.md) / [オーナーが選ぶ設計の選択肢](docs/DESIGN_OPTIONS.md) / [論文の骨子](docs/PAPER_OUTLINE.md) / [作業ログ](docs/LOG.md) / [ライセンスの注意](NOTICE.md)

## ライセンス
MIT（[LICENSE](LICENSE)）。実行時ライブラリ 2 つ（Java の `TorideRt.java`、Python の `toride_rt.py`）も、libcob を見ずにクリーンルームで書き直したので MIT（[NOTICE.md](NOTICE.md)、[オーナーの決定](docs/DECISIONS.md)）。
