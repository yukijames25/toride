# クリーンルームでの書き直しの仕様（実行時ライブラリ 2 つ: TorideRt.java と toride_rt.py）

[オーナーの決定](DECISIONS.md)（2026-12-01、2 回目）に基づき、libcob から移植した 2 つの実行時ライブラリ
- `toride/migrate/runtime/java/TorideRt.java`
- `toride/migrate/runtime/python/toride_rt.py`

を、**libcob も、この 2 ファイルのどの版も見ずに**書き直して MIT に戻すための取り決め。
この文書の「外側の取り決め」は、元のファイルの公開されている名前・引数・定数だけを機械的に取り出したもの
（Java は `javap -public -constants`、Python は `inspect` で公開の名前と引数）。処理の中身は一切含まない。

## 書き直す人が守ること

**見てはいけないもの**
- GnuCOBOL / libcob のソースコード（`*.c` `*.h`、配布物の中身、パッケージのヘッダ、Web 上のソース表示も含む）
- `TorideRt.java` と `toride_rt.py` の本文。**どの版も**（`build/9h`・`main`・ブランチ `cleanroom/toride-rt`・プルリクエスト #2 のもの）。
  その git の履歴・差分（`git log -p` `git show` `git blame` `git diff` など）も
- ブランチ `cleanroom/toride-rt` とプルリクエスト #2 の中身（説明・差分・その `docs/LOG.md` の記述）
- `docs/BACKEND_JAVA.md` と `docs/BACKEND_PYTHON.md` の、実行時ライブラリの節（「Runtime」「Runtime design」「Known deviations」）

**見てよいもの**
- この文書（外側の取り決め）、`docs/DECISIONS.md`、`NOTICE.md`
- COBOL の規格・GnuCOBOL の**利用者向け**マニュアル（Programmer's Guide など、ソースでないもの）
- `cobc` で作ったプログラムを実際に動かした結果（観測）。差分テストはまさにこれと比べる
- 生成側 `toride/migrate/backends/java/gen.py`・`toride/migrate/backends/python/gen.py`（どの関数をどう呼ぶか）
- テスト `tests/`（ただし実行時ライブラリの本文をそのまま写したようなものがあれば、それは見ない）と `eval/`

## 終わりの条件
1. 新しい 2 ファイルを、先頭を MIT の表示（`SPDX-License-Identifier: MIT`）にして置き換える。下の外側の取り決めを変えない
   （生成側 `gen.py` を直さずに動くこと）
2. 全テスト（`python -m pytest`）が通る。特に cobc と出力を比べる差分テスト（`tests/migrate/backend_java`、`tests/migrate/backend_python`）
3. `eval` の指標 1（dev・heldout、toride-rule、Python と Java）と指標 4 を測り直し、元の結果と同じか違いを `docs/RESULTS.md` に書く
4. `NOTICE.md`・`README.md`・`pyproject.toml` を MIT だけに戻し、`LICENSES/` を外す。`docs/DECISIONS.md` に「書き直し完了」を、
   `docs/LOG.md` に作業の記録を残す。書き直した人が上の「見てはいけないもの」を見ていないことも書く

## 外側の取り決め: Java（`javap -public -constants` の出力そのまま。`TorideRt$Field` は入れ子クラス `TorideRt.Field`）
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

## 外側の取り決め: Python（`toride_rt` の公開の名前と引数。`inspect` で取り出したもの）
```
# module toride_rt  __all__ = ['Field', 'Dec', 'Runtime', 'StopRun', 'Abort']

class Abort(Exception):
    def __init__(self, code, message='')
D0 = Dec(0, 0)
D1 = Dec(1, 0)

class Dec(object):
    def __init__(self, v, s=0)
    def int(self)
    s = <member 's' of 'Dec' objects>
    def sign(self)
    v = <member 'v' of 'Dec' objects>
EXC = [False]

class Field(object):
    def __init__(self, buf, off, length, cat='X', digits=0, scale=0, signed=False, usage='D', sl=False, ss=False, pic=None, just=False, bwz=False)
    all_lit = <member 'all_lit' of 'Field' objects>
    def at(self, delta)
    buf = <member 'buf' of 'Field' objects>
    bwz = <member 'bwz' of 'Field' objects>
    def bytes(self)
    cat = <member 'cat' of 'Field' objects>
    def dec(self)
    digits = <member 'digits' of 'Field' objects>
    def int(self)
    just = <member 'just' of 'Field' objects>
    len = <member 'len' of 'Field' objects>
    lim = <member 'lim' of 'Field' objects>
    off = <member 'off' of 'Field' objects>
    pic = <member 'pic' of 'Field' objects>
    runs = <member 'runs' of 'Field' objects>
    scale = <member 'scale' of 'Field' objects>
    def set(self, data)
    signed = <member 'signed' of 'Field' objects>
    sl = <member 'sl' of 'Field' objects>
    ss = <member 'ss' of 'Field' objects>
    usage = <member 'usage' of 'Field' objects>

class Fig(object):
    def __init__(self, pat, name)
    def fill(self, n)
    name = <member 'name' of 'Fig' objects>
    pat = <member 'pat' of 'Fig' objects>
HIGH = <toride.migrate.runtime.python.toride_rt.Fig object at 0x0000022DC3DEF790>
LOW = <toride.migrate.runtime.python.toride_rt.Fig object at 0x0000022DC3DEF7C0>

class LineFile(object):
    def __init__(self, rt, name, assign, record, record_max, status=None)
    def close(self)
    def open(self, mode)
    def read(self, has_at_end=False)
    def write(self, rec)
NAN = Dec(0, None)

class NextSentence(Exception):

class NumLit(Field):
    d = <member 'd' of 'NumLit' objects>
    def dec(self)
    def int(self)
    text = <member 'text' of 'NumLit' objects>
QUOTE = <toride.migrate.runtime.python.toride_rt.Fig object at 0x0000022DC3DEF7F0>
RT_VERSION = '0.1.0'

class Runtime(object):
    def __init__(self, stdin, stdout, workdir)
    def accept(self, f)
    def display(self, items, no_advancing=False, stderr=False)
    def finish(self)
SPACE = <toride.migrate.runtime.python.toride_rt.Fig object at 0x0000022DC3A946A0>

class StopRun(Exception):
    def __init__(self, code=None)
ZERO = <toride.migrate.runtime.python.toride_rt.Fig object at 0x0000022DC3DEF760>
def acmp(a, b)
def all_lit(data)
def alnum(data)
def cmp_numdisp(f, n)
def cmp_raw(a, b)
def dcmp(a, b)
def dint(n)
def display_bytes(x)
def divide_rem(dividend, divisor, q, r, rounded=False, keep=False)
def exit_code(n)
def fn_abs(d)
def fn_integer(d)
def fn_integer_part(d)
def fn_lower(x)
def fn_max(*args)
def fn_min(*args)
def fn_mod(a, b)
def fn_numval(x)
def fn_rem(a, b)
def fn_reverse(x)
def fn_trim(x, mode=None)
def fn_upper(x)
def get_dec(f)
def init_item(f)
def initialize(delta, plan)
def inspect_convert(f, src, to, before=None, after=None)
def inspect_replace(f, items)
def inspect_tally(f, items)
def intfield(n)
def is_alphabetic(x)
def is_alphabetic_lower(x)
def is_alphabetic_upper(x)
def is_numeric(f)
def move(src, dst)
def ncmp(a, b)
def numlit(text)
def p10(n)
def refmod(f, start, length=None)
def set_int(f, n)
def set_value(f, value)
def store(f, d, rounded=False, keep=False)
def string_stmt(sources, into, pointer=None)
def strlit(data)
def unstring(src, delims, intos, pointer=None, tallying=None)
```
