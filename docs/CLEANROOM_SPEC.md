# クリーンルームでの書き直しの仕様（TorideRt.java）

[オーナーの決定](DECISIONS.md)に基づき、LGPL の libcob から移植した `toride/migrate/runtime/java/TorideRt.java` を、
**libcob を見ずに**書き直して MIT に戻すための取り決め。この文書は、元のファイルの「外側」（公開されている名前・引数・定数）だけを、
`javap -public -constants` で機械的に取り出して書いたもの。処理の中身は一切含まない。

## 書き直す人が守ること

**見てはいけないもの**
- GnuCOBOL / libcob のソースコード（`*.c` `*.h`、配布物の中身、Web 上のソース表示も含む）
- いまの `toride/migrate/runtime/java/TorideRt.java` の本文、その git の履歴・差分（`git log -p` `git show` `git blame` など）
- `docs/BACKEND_JAVA.md` の「Runtime」の節（元の実装の説明を含むため）

**見てよいもの**
- この文書（外側の取り決め）
- COBOL の規格・GnuCOBOL の**利用者向け**マニュアル（Programmer's Guide など、ソースでないもの）
- `cobc` で作ったプログラムを実際に動かした結果（観測）。差分テストはまさにこれと比べる
- `toride/migrate/runtime/python/toride_rt.py`（cobc の観測から作った独立の実装。MIT）
- 生成側 `toride/migrate/backends/java/gen.py`（どの関数をどう呼ぶか）と、テスト `tests/migrate/backend_java/`、`eval/`

## 終わりの条件
1. 新しい `TorideRt.java` を、先頭を MIT の表示（`SPDX-License-Identifier: MIT`）にして置き換える。下の外側の取り決めを変えない（生成側を直さずに動くこと）
2. 全テスト（`python -m pytest`）が通る。特に `tests/migrate/backend_java`（cobc と出力を比べる差分テスト）
3. `eval` の指標 1（dev・heldout の toride-rule / java）と指標 4 を測り直し、元の結果（12/12）と同じか、違いを `docs/RESULTS.md` に書く
4. `NOTICE.md`・`README.md`・`pyproject.toml` を MIT だけに戻し、`docs/DECISIONS.md` に「書き直し完了」を、`docs/LOG.md` に作業の記録を残す。
   書き直した人が上の「見てはいけないもの」を見ていないことも書く

## 外側の取り決め（公開されている名前・引数・定数）

`javap -public -constants` の出力そのまま（`TorideRt$Field` は入れ子クラス `TorideRt.Field`）。

```
public final class TorideRt {
  public static final int T_GROUP = 1;
  public static final int T_DISPLAY = 16;
  public static final int T_BINARY = 17;
  public static final int T_PACKED = 18;
  public static final int T_ALNUM = 33;
  public static final int T_ALL = 34;
  public static final int T_ALNUMED = 35;
  public static final int T_NUMED = 36;
  public static final int ZERO = 48;
  public static final int SPACE = 32;
  public static final int HIGH = 255;
  public static final int LOW = 0;
  public static final int QUOTE = 34;
  public boolean err;
  public static TorideRt$Field alnum(byte[], int, int, boolean);
  public static TorideRt$Field group(byte[], int, int);
  public static TorideRt$Field display(byte[], int, int, int, int, boolean, boolean, boolean, boolean);
  public static TorideRt$Field binary(byte[], int, int, int, int, boolean);
  public static TorideRt$Field packed(byte[], int, int, int, int, boolean);
  public static TorideRt$Field edited(byte[], int, int, boolean, int, int, boolean, boolean, boolean, java.lang.String);
  public static byte[] bytes(java.lang.String);
  public static TorideRt$Field lit(java.lang.String);
  public static TorideRt$Field numLit(java.lang.String, int, int);
  public static TorideRt$Field all(java.lang.String);
  public TorideRt(java.io.InputStream, java.io.PrintStream, java.nio.file.Path);
  public TorideRt$Stop stop(long);
  public void finish();
  public void flush();
  public void cobMove(TorideRt$Field, TorideRt$Field);
  public void move(TorideRt$Field, TorideRt$Field);
  public void moveLit(TorideRt$Field, TorideRt$Field);
  public void moveFig(int, TorideRt$Field);
  public void moveLitDisplay(TorideRt$Field, int, TorideRt$Field);
  public void moveAllLit(TorideRt$Field, TorideRt$Field);
  public java.math.BigDecimal num(TorideRt$Field);
  public boolean store(java.math.BigDecimal, TorideRt$Field, boolean, boolean);
  public static java.math.BigDecimal add(java.math.BigDecimal, java.math.BigDecimal);
  public static java.math.BigDecimal sub(java.math.BigDecimal, java.math.BigDecimal);
  public static java.math.BigDecimal mul(java.math.BigDecimal, java.math.BigDecimal);
  public static java.math.BigDecimal neg(java.math.BigDecimal);
  public java.math.BigDecimal div(java.math.BigDecimal, java.math.BigDecimal);
  public java.math.BigDecimal pow(java.math.BigDecimal, java.math.BigDecimal);
  public static int ncmp(java.math.BigDecimal, java.math.BigDecimal);
  public static java.math.BigDecimal dec(long);
  public int toInt(TorideRt$Field);
  public static int toInt(java.math.BigDecimal);
  public void setInt(TorideRt$Field, int);
  public void addInt(TorideRt$Field, int);
  public int cmp(TorideRt$Field, TorideRt$Field);
  public boolean isNumeric(TorideRt$Field);
  public boolean isAlpha(TorideRt$Field, int);
  public void display(boolean, boolean, TorideRt$Field...);
  public void accept(TorideRt$Field);
  public void inspectInit(TorideRt$Field, boolean);
  public void inspectStart();
  public void inspectBefore(TorideRt$Field);
  public void inspectAfter(TorideRt$Field);
  public void inspectCharacters(TorideRt$Field);
  public void inspect(int, TorideRt$Field, TorideRt$Field);
  public void inspectConverting(TorideRt$Field, TorideRt$Field);
  public void inspectFinish();
  public void stringInit(TorideRt$Field, TorideRt$Field);
  public void stringDelimited(TorideRt$Field);
  public void stringAppend(TorideRt$Field);
  public void stringFinish();
  public void unstringInit(TorideRt$Field, TorideRt$Field);
  public void unstringDelimited(TorideRt$Field, boolean);
  public void unstringInto(TorideRt$Field, TorideRt$Field, TorideRt$Field);
  public void unstringTallying(TorideRt$Field);
  public void unstringFinish();
  public TorideRt$Field fnUpper(TorideRt$Field);
  public TorideRt$Field fnLower(TorideRt$Field);
  public TorideRt$Field fnReverse(TorideRt$Field);
  public TorideRt$Field fnTrim(TorideRt$Field, int);
  public java.math.BigDecimal fnMod(java.math.BigDecimal, java.math.BigDecimal);
  public java.math.BigDecimal fnRem(java.math.BigDecimal, java.math.BigDecimal);
  public static java.math.BigDecimal fnInteger(java.math.BigDecimal);
  public static java.math.BigDecimal fnIntegerPart(java.math.BigDecimal);
  public static java.math.BigDecimal fnAbs(java.math.BigDecimal);
  public TorideRt$FileH file(java.lang.String, java.lang.String, TorideRt$Field, TorideRt$Field);
}
public final class TorideRt$Field {
  public final byte[] b;
  public final int off;
  public final int size;
  public final int type;
  public final int digits;
  public final int scale;
  public final boolean sign;
  public final boolean lead;
  public final boolean sep;
  public final boolean just;
  public final boolean bwz;
  public TorideRt$Field at(long);
  public TorideRt$Field ref(long, long);
  public TorideRt$Field ref(long);
  public byte[] bytes();
}
public final class TorideRt$FileH {
  public void open(int);
  public int read(boolean);
  public void write(TorideRt$Field);
  public void close();
}
public final class TorideRt$Stop extends java.lang.RuntimeException {
  public final int rc;
}
```
