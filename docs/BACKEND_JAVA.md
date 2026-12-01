# Java back end (rule-based COBOL -> Java)

```python
from toride.migrate.backends.java import generate, translate_file
generate(program, out_dir, class_name="Main") -> path of Main.java   # also copies TorideRt.java
translate_file("x.cob", out_dir) -> path of Main.java
```
CLI: `python -m toride.migrate.backends.java x.cob -o out_dir` (exit 2 = `UnsupportedFeature`, 1 = parse error).
Build and run: `javac -d out out/Main.java out/TorideRt.java && java -cp out Main < stdin.txt`.

The oracle is the binary built by GnuCOBOL 3.1.2 (`cobc -x`). Equivalence is claimed only as far as the
differential tests in `tests/migrate/backend_java/` show it; every generated file says so in its header.

## Translation scheme (`toride/migrate/backends/java/gen.py`)

- One class, contract 3: `public static int run(InputStream, PrintStream, Path)` creates a new instance (all
  program state is in instance fields: one `byte[]` per 01/77 record, one `TorideRt.Field` view per data item,
  one `int` per index-name) and returns the exit code. `System.exit` only in `main`. No mutable statics.
- **Control flow.** Every paragraph is a method `int pN_NAME()`. Its result is `-1` (fell through / EXIT
  PARAGRAPH), a paragraph index (GO TO), or `-(k+2)` (EXIT SECTION: behave as if paragraph `k`, the last of the
  section, had just ended). `perform(first, last)` is the dispatch loop: it runs paragraphs in source order and
  returns when the end of `last` is reached - the same rule as cobc's perform stack, where only the innermost
  active PERFORM is checked. So PERFORM / PERFORM THRU, fall-through, GO TO out of a performed range (the range
  stays active until its last paragraph ends), sections, and recursion behave as in the original. The main
  program is `perform(0, -1)`; falling off the end or STOP RUN throws `TorideRt.Stop`, caught in `run`.
  NEXT SENTENCE is a labelled `break` out of the sentence block; inline PERFORM loops are labelled `for(;;)`
  loops (EXIT PERFORM / CYCLE are labelled breaks). Jumps are written `if (true) return ...;` so javac accepts
  statements after them.
- **64KB limit.** Paragraphs larger than ~1200 IR nodes are split into `_partN` methods at statement / sentence
  boundaries; field set-up and VALUE initialisation are split into `setupN()` / `initN()` methods.
- Statements become calls into the runtime; each is preceded by `// line N: <COBOL text>`. Names derive from the
  COBOL names (`f_WS_COUNT`, `p3_2000_STORE`).
- cobc's compile-time choices that are visible in behaviour are reproduced in the generator: literal MOVEs
  folded by `cb_build_move_literal` (`MOVE "1.2.3" TO PIC 9(9)` stores `00001.2.3`; `MOVE -6 TO group` stores `6`), which operand is
  re-read per target (`ADD A TO B C` vs `ADD A B TO C D`), numeric vs alphanumeric comparison by operand class,
  88-levels and EVALUATE objects expanded to ordinary relations, figurative moves by category.

## Runtime（2026-12-01 にクリーンルームで書き直し、MIT）

`toride/migrate/runtime/java/TorideRt.java` は、GnuCOBOL / libcob のソースも、それまでの実装（libcob から移植していたもの）も見ない担当が、
COBOL の規格と cobc 3.1.2 の観測だけから書き直した（[DECISIONS.md](DECISIONS.md)、[CLEANROOM_SPEC.md](CLEANROOM_SPEC.md)、
プルリクエスト #4）。以前この節にあった「libcob からの移植」という説明と、cobc と合わない場面の一覧は、古い実装のものなので消した。

- 規則の根拠: ファイル内の "observed" のコメントと [LOG.md](LOG.md) の「クリーンルーム書き直し（2 回目）」
- 動作の確かめ方: cobc と出力を突き合わせる差分テスト（`tests/migrate/backend_java/`）と、指標 1（[RESULTS.md](RESULTS.md)。書き直し後も 4 条件すべて 12/12）
- cobc と合わない場面が見つかったら、ここではなくテストとファイル内のコメントに書く

## Unsupported (raises `UnsupportedFeature`, never guessed)

Everything the front end rejects, plus in this back end: SEARCH / SEARCH ALL; numeric intrinsic functions used
as a data operand (`DISPLAY FUNCTION MOD(..)`, `MOVE FUNCTION ...`), `MAX`, `MIN`, `NUMVAL`, `INTEGER`,
`INTEGER-PART`, `ABS` (not yet verified); exponentiation with a non-integer exponent (cobc uses floating
point); `MOVE "non-digit literal" TO` a COMP / COMP-3 item and comparison of a signed or non-integer numeric
literal with a non-numeric operand (cobc folds both at compile time: `MOVE "X" TO PIC S9(4) COMP-3` gives
`+0040`); comparison of a DISPLAY numeric item with a numeric literal outside the item's range (negative vs unsigned, more integer or decimal digits than the picture: cobc decides these at compile time in `compare_field_literal`, e.g. `IF V9(4)-item < -2` is true); MOVE of a signed numeric literal to a group of 16+ bytes more than the literal; table items without subscripts outside `LENGTH`; `ORGANIZATION SEQUENTIAL`; EXIT PERFORM outside an
inline PERFORM; EXIT SECTION outside a section; arithmetic on index-names; DIVIDE ... REMAINDER with several
targets.

## Tests

`python -m pytest tests/migrate/backend_java -q` (needs cobc and a JDK; skipped otherwise)
- `test_samples.py`: 12 dev programs x 49 sample cases, exact stdout / exit code / written files.
- `test_oracle.py`: seeded probe programs (arithmetic, MOVE incl. edited pictures and figuratives, comparisons
  and class/sign tests, STRING / UNSTRING / INSPECT, control flow and initial storage) - cobc binary vs Java.
  `TORIDE_ORACLE_N` (cases per topic, default 250) and `TORIDE_ORACLE_SEEDS` widen the sweep.
- `test_robustness.py`: per dev program `TORIDE_FUZZ_N` (default 200) seeded damaged stdin / input files.
- `test_contract.py`: entry point shape, no mutable statics, `UnsupportedFeature` cases.
