# SAST 差分（指標 3: 脆弱性を持ち込まない）

移行前（COBOL）と移行後（Python / Java）をそれぞれ静的検査し、**移行で新しく入った弱点の分類**を報告する部品。
パッケージは `toride.migrate.sast`。核は stdlib だけで動き、bandit / semgrep は「あれば使う」。

```
python -m toride.migrate.sast --before 元のディレクトリ --after 移行後のディレクトリ [--json out.json]
終了コード: 0 = 持ち込みなし / 1 = 持ち込みあり / 2 = 設定エラー（パスがない・検査できるファイルがない）
```

## 何を調べるか

| 対象 | 検査エンジン | 内容 |
|---|---|---|
| COBOL | `toride-cobol`（自前） | 下の表のパターン。固定形式の注釈行・継続行・73 桁目以降を考慮 |
| Python | `bandit` + `semgrep`（`rules/python.yml`）+ `toride-python`（自前・ast） | 下の表 |
| Java | `semgrep`（`rules/java.yml`）+ `toride-java`（自前・正規表現） | 下の表 |

| 分類（slug） | CWE | COBOL 側の規則 | 移行後で見るもの |
|---|---|---|---|
| command-injection | CWE-78 | `CALL "SYSTEM"` などにリテラルでない引数（COB-CMD-001）／固定コマンド（-002, low） | `os.system`・`shell=True`・`Runtime.exec`・`ProcessBuilder` |
| path-traversal | CWE-22（73 も同じ分類） | ACCEPT / READ した値が動的 ASSIGN のファイル名になる（COB-PATH-001） | 入力から作ったパスを `open()`・`File`・`resolve()` などへ |
| sql-injection | CWE-89 | `EXECUTE IMMEDIATE` / `PREPARE ... FROM :var`、STRING で入力入りの SQL を作る（COB-SQL-001/002） | SQL 文の連結・f-string・`String.format` |
| hardcoded-credentials | CWE-798（259 も） | PASSWORD / PASSWD / PWD / SECRET / TOKEN / 修飾付き KEY の VALUE・MOVE・比較（COB-CRED-001） | 同じ名前規則で代入・既定引数・比較 |
| sensitive-logging | CWE-532 | 上と同じ名前の項目を DISPLAY（COB-LOG-001） | `print`・`stdout.write`・`println`・ロガー |
| code-injection | CWE-95 | （COBOL には相当なし） | `eval` / `exec` / `compile`、`ScriptEngine.eval` |
| insecure-deserialization | CWE-502 | （なし） | `pickle`・`marshal`・`yaml.load`、`ObjectInputStream` |
| weak-crypto / weak-random | CWE-327 / 330 | （なし） | MD5・SHA-1・DES・ECB、秘密らしい値への `random` |
| xxe | CWE-611 | （なし） | 外部実体を止めていない XML パーサ |
| insecure-temp-file | CWE-377 | （なし） | `mktemp`、`/tmp` の固定パス、`createTempFile` |
| integer-overflow（info） | CWE-190 | 金額らしい項目の計算に ON SIZE ERROR がない（COB-ARITH-001） | — |
| unchecked-index（info） | CWE-129 | 入力を範囲確認なしで添字に使う（COB-IDX-001） | — |
| imprecise-arithmetic（info） | CWE-1339 | — | 金額らしい変数に `float` / `double` |

各規則は id・CWE・重大度・1 行の理由を持つ（`cobol_checks.RULES`、`python_checks.RULES`、`java_checks.RULES`、semgrep は各規則の `metadata`）。

## CWE への正規化と重複の扱い

- すべての検出を `SastFinding`（tool, rule_id, cwe, category, severity, file, line, message, snippet）にそろえる。
- 近い CWE は 1 つの分類にまとめる（例: CWE-22 と 73、CWE-798 と 259、CWE-94 と 95）。対応表は `model.CATEGORIES`。表にない CWE は `cwe-703` のように単独の分類になる。
- bandit は eval/exec を CWE-78、XML を CWE-20 と報告するので、それぞれ CWE-95・CWE-611 に付け替える（`runner.BANDIT_CWE_OVERRIDE`）。
- bandit の「注意書き」（import の指摘 B4xx、assert、try/except/pass）は `info` に落とす（`runner.BANDIT_INFO_IDS`）。
- 重大度は info / low / medium / high の 4 段階。
- **重複の統合**: 同じファイル・同じ行（行の範囲が重なる場合を含む）・同じ分類の検出は 1 件にまとめ、どのエンジンが出したかは `tool` と `also_reported_by` に残す。
- 認証情報の検出では、スニペット中の文字列リテラルを `"***"` に伏せる（報告に秘密を写さない）。

## 差分の意味

行番号も規則 id も言語をまたいで対応しないので、**分類単位**で比べる。

- **持ち込み（introduced）**: 移行後にあって、移行前にない分類。件数も出す。
- **引き継ぎ（carried over）**: 両方にある分類。弱点のある元を忠実に移した場合はここ。持ち込みではないが、必ず報告する。
- **解消（removed）**: 移行前にだけある分類。
- 同じ分類で件数が増えた場合は「要確認」として判定文に出す。`--strict-counts`（`strict_counts=True`）で持ち込み扱いにできる。
- `info` は一覧に出すが判定には使わない。しきい値は `--min-severity`（`min_severity=`）で変えられる。

## 「持ち込み 0 件」の意味と限界

判定文は必ず範囲を付けて言う: 「新しく持ち込まれた検出: 0 件（検査ツールの既知パターンの範囲で。実行した検査: …。脆弱性がないことの証明ではありません）」。

- これは**パターン検査**。規則にない弱点、複数の関数・ファイルをまたぐデータの流れ、設計上の問題、実行時ライブラリ内部の問題は見つけられない。0 件は「見つからなかった」であって「ない」ではない。
- 入力の追跡は粗い。COBOL は ACCEPT / READ を起点に MOVE・STRING・UNSTRING・COMPUTE を順序なしでたどるだけ。Python は関数内だけ、Java の自前検査はファイル単位で、「正規化して確かめている」かどうかの判定も大まか。
- 名前に頼る規則（パスワード・金額）は、名前が変われば外れる。逆に `WS-TOKEN`（字句の意味）のような誤検出もある。両側に同じ名前規則を使うことで、差分としては安定させている。
- 件数は言語をまたいで厳密には比べられない（1 文が複数行に分かれる等）。そのため既定では「分類が新しいか」で判定する。
- ツールが動かなかった場合は**黙って合格にしない**。状態を「スキップ（未導入）」「失敗（理由）」として報告と判定文に出す。自前検査は常に動く。全部そろっていることを条件にしたいときは `--require-tools`。
- 検査できるファイルが片側に 1 つもないときは「判定できません」（終了コード 2）。

## 外に出さないこと

- semgrep は**このパッケージ内のローカル規則ファイルだけ**で動かす: `semgrep scan --config <rules/*.yml の絶対パス> --metrics=off --disable-version-check --oss-only --no-rewrite-rule-ids --no-git-ignore --json --quiet -- <ファイル>`。レジストリ名（`auto`, `p/...`）や URL は `semgrep_argv` が拒否する。
- 子プロセスの環境は作り直す: トークン類は引き継がず、`SEMGREP_SEND_METRICS=off`、`SEMGREP_ENABLE_VERSION_CHECK=0`、プロキシ変数はすべて閉じたループバック（`127.0.0.1:9`）に向ける。設定ファイルは一時ディレクトリに置く。
- bandit はネットワークを使わない。

## 規則の足し方

1. **COBOL**: `cobol_checks.py` の `RULES` に `Rule(id, CWE, 重大度, 理由)` を足し、`scan_source` に判定を書く。
2. **Python / Java（semgrep）**: `rules/python.yml` / `rules/java.yml` に規則を足す。`metadata: {cwe: "CWE-xx", toride-severity: info|low|medium|high}` は必須。レジストリの規則は写さず、自分で書く。
3. **Python / Java（自前）**: semgrep がない環境でも拾いたい重要なものは `python_checks.py` / `java_checks.py` にも足す。
4. 新しい CWE をまとめたいときは `model.CATEGORIES` に分類を足す。足さなければ `cwe-xxx` という単独の分類になる。
5. `tests/migrate/sast/` に「当たる例」と「当たらない例」を両方足す。COBOL 側と移行後側で同じ弱点が同じ分類になることを、組のフィクスチャで確かめる。

## API

```python
from toride.migrate.sast import scan_cobol, scan_python, scan_java, scan_paths, sast_diff
before = scan_cobol("orig/")             # SastReport
after = scan_python("migrated/")         # bandit + semgrep + 自前
diff = sast_diff(before, after)          # SastDiff
diff.verdict; diff.introduced; diff.carried_over; diff.removed; diff.exit_code
diff.to_plugin_result()                  # toride.core.result.PluginResult
```
