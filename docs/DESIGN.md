# 設計（実装の契約）

要件は ../REQUIREMENTS.md、優先順位は PLAN.md。ここは「部品どうしの約束」だけを書く。
オーナーが選ぶべき設計の選択は DESIGN_OPTIONS.md に案として残す（ここで一つに絞らない所は「既定」と書く）。

## 全体
```
toride/
  cli.py            B: ラボの入口。プラグインを並べるだけ
  core/result.py    共通の結果形式（PluginResult / Finding / Table → JSON）
  lab/report.py     B: 結果 JSON → 1 枚の HTML
  migrate/          C: 移行 + 差分テスト + mutation + SAST 差分
    cobol/          COBOL フロントエンド（字句・構文 → IR）
    backends/       IR → Python / Java
    runtime/        COBOL の意味を持つ実行時ライブラリ（Python / Java）
    difftest/       実行・突き合わせ・入力生成（ランダム / 境界値 / カバレッジ）
    mutation/       意味の違いの仕込み
    sast/           移行前後の SAST 差分
  attack/           D: 自分のローカルアプリへの攻撃テスト（loopback 限定）
  shield/           A: 個人の点検（質問票・完全オフライン）
eval/               公開データだけの評価（コーパス・ベースライン・実験スクリプト）
```
核は stdlib だけ（無料・オフライン）。cobc / javac / bandit / semgrep は「あれば使う」。

## 契約 1: 移行対象プログラムの入出力モデル
- 入力 = 標準入力（ACCEPT が 1 行ずつ読む）＋ 作業ディレクトリの入力ファイル（LINE SEQUENTIAL）
- 出力 = 標準出力（DISPLAY）＋ 終了コード ＋ 作業ディレクトリに書かれたファイル
- 日時・乱数など非決定的なものは対象外
- 比較はバイト列で厳密一致（stdout、終了コード、出力ファイル）。stderr は記録のみ

## 契約 2: テストケース（JSON）
```json
{"id": "rand-000017", "origin": "random|boundary|coverage|sample|manual",
 "stdin_b64": "...", "files": {"INPUT.DAT": "<base64>"}}
```
バイト列を扱うため base64（SJIS や不正バイトも入れられる）。

## 契約 3: 移行先プログラムのエントリポイント（ベースラインにも同じ条件を課す）
- Python: モジュールに `run(stdin, stdout, workdir) -> int`（stdin/stdout はバイナリのファイル風オブジェクト、戻り値は終了コード）。
  `if __name__ == "__main__": sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))` を付ける。
  `sys.exit` / グローバル状態の持ち越し / workdir 以外へのアクセスはしない。
- Java: `public static int run(java.io.InputStream stdin, java.io.PrintStream stdout, java.nio.file.Path workDir)` を持つクラス（既定名 `Main`）と `main`。
  `System.exit` は `main` の中だけ。ハーネスは 1 つの JVM でケースごとに新しい ClassLoader で `run` を呼ぶ。
- COBOL（元）: `cobc -x` で作った実行ファイルを、ケースごとの一時ディレクトリで実行。

## 契約 4: IR
`toride/migrate/cobol/ir.py` の dataclass 群が唯一の定義。JSON に直列化できること。
記憶域はバイト列モデル: 01 レベルごとに 1 本の bytearray、基本項目は (offset, length, PIC, USAGE) の「窓」。
集団項目 MOVE・REDEFINES・レコード入出力・文字コード（バイト単位の切り捨て）を元と同じにするため。

## 契約 5: プラグイン
`toride.<pkg>.plugin` が `NAME`, `HELP`, `add_arguments(parser)`, `run(args) -> PluginResult` を持つ。cli.py 参照。

## 安全の約束（コードで強制し、テストで確かめる）
- attack は loopback（127.0.0.0/8, ::1）だけ。名前解決後の全アドレスで判定し、リダイレクト先も同じ判定。外部ホストは実行前に拒否
- どの部品もネットワーク送信をしない（semgrep は `--metrics=off`・ローカルルールのみ）。クラウド AI 連携は既定オフで、利用者が明示したコマンドだけ
- エクスプロイトの生成はしない。attack が送るのは「穴の有無を判定する最小の入力」だけ

## 評価の約束
- コーパス・入力の種・mutation 演算子・判定規則を **先にコミット** してから測る
- heldout コーパスは変換器を凍結（コミット）した後に初めて流す。結果を見て変換器を直したら「heldout 後の修正」と明記し、凍結時点の数字を主に報告する
- 数字は `eval/` のスクリプトの出力をそのまま書く
