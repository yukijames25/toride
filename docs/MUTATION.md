# 違いの仕込み（`toride.migrate.mutation`）

指標 2（eval/PROTOCOL.md）のための部品。正しい移行の **IR に意味の違いを 1 か所だけ**入れ、ふつうのバックエンドで作り直す。
同じ mutant を Python でも Java でも作れる。差分テストが元の COBOL との違いを見つけられるかを測る。

```python
from toride.migrate import mutation as M
ms  = M.enumerate_mutants(program)            # 決まった順。Mutant(id, operator, line, description, target)
sel = M.select_mutants(ms, k=30, seed=20261201)
p2  = M.apply_mutant(program, sel[0])         # 新しい Program。元の IR は変えない
path = M.materialize("x.cob", sel[0], out_dir, lang="python")   # PythonTarget(path) / lang="java" は JavaTarget(path)
```
```
python -m toride.migrate.mutation list x.cob [--json] [--rt] [--select 30]
python -m toride.migrate.mutation materialize x.cob 'ROUND-DROP@L123#0' -o DIR [--lang python|java]
```
id は `演算子@L行#その行での通し番号`。`apply_mutant` は IR を dict 経由で複製してから変える（共有されている Ref も別物になる）。

## 演算子（測る前に固定する一覧）

| id | 何の間違いを模したか |
|---|---|
| ROUND-DROP | ROUNDED を落とし、四捨五入のはずが切り捨てになる |
| ROUND-ADD | 切り捨てのはずの所を四捨五入してしまう（小数が余らない所は対象外） |
| SIZEERR-DROP | ON SIZE ERROR の処理を落とし、桁あふれを黙って切り捨てる（NOT ON SIZE ERROR の中身は常に実行） |
| SIZEERR-ADD | 黙って上位桁を落とすはずの所で、桁あふれ時に値を変えない |
| PIC-WIDEN | 整数部を 1 桁広げる（広い整数型を使い、上位桁の切り捨てが消える） |
| PIC-NARROW | 整数部を 1 桁狭める（元より早く上位桁が落ちる） |
| PIC-SCALE | 小数部を 1 桁増減する（浮動小数点・精度のずれ） |
| SIGN-DROP | 符号付き項目を符号なしにする（負の値の符号が消える） |
| SIGN-ADD | 符号なし項目を符号付きにする（絶対値になるはずが負のまま残る） |
| ALNUM-LEN | PIC X の長さを 1 バイト増減する（文字数とバイト数の取り違え、詰め・切り捨て） |
| JUST-FLIP | JUSTIFIED RIGHT の有無を逆にする（右寄せ・切る側の間違い） |
| EDIT-PIC | 編集 PICTURE を 1 か所だけ変える（ゼロ抑制の位置を 1 つ、カンマ抜け。全体の幅は同じ） |
| INIT-VALUE | 初期値 VALUE の間違い（0 と 1、空白とゼロ、数値は最後の桁を 1） |
| REL-BOUNDARY | 比較の境界を 1 つずらす（< と <=、> と >=。IF / EVALUATE / SEARCH の条件） |
| THRU-BOUND | 88 レベル・EVALUATE の THRU 範囲の端を 1 つずらす |
| CONST-NUDGE | 算術文・MOVE の数値定数の最後の桁を 1 だけ変える（定数の写し間違い） |
| ARITH-ORDER | COMPUTE の途中の割り算を整数除算にする（COBOL は途中の小数を保つ）。IR では `(a - REM(a, b)) / b` |
| MOVE-TRUNC | 英数字 MOVE の写す長さを 1 バイトずらす（切り捨てる MOVE、部分参照つきの MOVE） |
| REFMOD-SHIFT | MOVE 以外の部分参照の開始位置・長さを 1 ずらす（0 始まりと 1 始まりの取り違え） |
| LOOP-BOUND | 繰り返しを 1 回ずらす（UNTIL の境界、前判定と後判定、TIMES ±1、FROM +1） |
| STR-DELIM | STRING の DELIMITED BY SIZE と SPACE、UNSTRING の ALL、INSPECT の ALL と LEADING / FIRST の取り違え |

入れなかったもの：USAGE-SWAP（DISPLAY / COMP / COMP-3 の入れ替えは、桁数が同じなら見える動作が変わらないため）。

**長さが変わる変更の決まり**（1 項目の間違いだけを表し、レコード全体をずらさないため）。項目のバイト長を変えてよいのは次のどれかのときだけ：
(1) バイト長が変わらない（COMP / COMP-3 の同じ大きさの範囲）、
(2) 入出力レコードでない WORKING-STORAGE にあり、自分も上位の集団項目も REDEFINES に関わらず、上位の集団項目がどこからも使われていない（参照・VALUE・88 なし）、
(3) PIC X に限り、すぐ後ろの空白の FILLER が増減分を吸収できる（他の項目の位置は動かない）。
変えたあとは、構文解析器と同じ規則で位置・長さ・OCCURS の間隔・バッファ長を計算し直す。
結果が不正になる場所（VALUE や比較の定数が入らなくなる、添字に小数が付く など）や、明らかに同じ動作になる場所は候補にしない。

### 別枠：実行時ライブラリの間違い（id が `RT-`、Python のみ）
文ではなくライブラリ全体の間違いを表す。バックエンドも実行時ライブラリも変えず、生成先に置かれた `toride_rt.py` の**写し**の末尾に差し替えを足す。
`enumerate_mutants(program, include_rt=True)` か `enumerate_rt_mutants(program)` で出る（既定では出ない＝手順書の「IR に適用」の一覧には含めない）。

| id | 何の間違いを模したか |
|---|---|
| RT-BANKERS | 四捨五入が銀行丸め（偶数丸め）になっている |
| RT-NOSTRIP | LINE SEQUENTIAL の WRITE が末尾の空白を落とさない |
| RT-CHARTRUNC | PIC X の切り捨てをバイトではなく cp932 の文字単位で行う（2 バイト文字を途中で切らず、半端を空白にする） |

## 選び方（`select_mutants`）
演算子ごとに層に分ける。各層の候補を、種と演算子名から作った乱数で並べ替える。演算子の順番も種で並べ替える。
その順に各演算子から 1 個ずつ取り、k 個（既定 30）になるか候補が尽きるまで繰り返す。候補の少ない演算子は全部入る。
種（既定 20261201）が同じなら結果は同じで、渡した候補の並び順にはよらない。

## stillborn と等価 mutant
- **stillborn**：生成できない（バックエンドが `UnsupportedFeature` などを出す）、またはビルド・起動できない mutant。**分母から除く**（手順書で決めた唯一の除外）。件数は記録する。
  実行はできて途中で例外になるものは stillborn ではなく、ふつうの「違い」として数える。
- **等価 mutant**：仕込んでも、どんな入力でも元と同じ動作になるもの（例：必ず代入してから使う項目の初期値、絶対にあふれない項目の桁）。
  機械的には見分けられないので、**未検出として分母に残す**。数字からは引かず、注記だけする。したがって検出率は下限寄りの数字になる。
- 表示される項目の桁を変える mutant などは、どの入力でもすぐ見つかる（易しい mutant）。演算子ごとの層別で、易しい演算子に偏らないようにしている。

## テスト
`python -m pytest tests/migrate/mutation`。演算子ごとに、小さな COBOL（`tests/migrate/mutation/programs`）で
「候補に出る」「生成・ビルドできる」「選んだ入力で元の cobc と出力が変わる」「仕込まない版は一致する」を確かめる。dev コーパスでは候補数と、選んだ mutant が stillborn でないことを確かめる。
