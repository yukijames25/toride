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

## Runtime (`toride/migrate/runtime/java/TorideRt.java`, one file, default package, stdlib only)

Ported function by function from libcob 3.1.2 (`move.c`, `numeric.c`, `common.c`, `strings.c`, `termio.c`,
`fileio.c`) rather than written from the COBOL standard, so that invalid data takes the same path:

- `Field` = (buffer, offset, size, type, digits, scale, sign flags, JUSTIFIED, BLANK WHEN ZERO, picture runs).
  `at(delta)` addresses OCCURS elements, `ref(start,len)` is reference modification. Bytes are never decoded
  into characters (Shift-JIS passes through); stdout is written as bytes.
- MOVE = `cob_move` with all conversion routines (alphanumeric->numeric scanning, `store_common_region`, packed,
  binary, editing `cob_move_display_to_edited`, de-editing) plus the raw-copy shortcuts cobc emits.
- Sign handling ports `cob_real_get_sign` / `put_sign` including their side effects (an invalid sign byte is
  rewritten to `0`). Numeric decoding of garbage follows `cob_decimal_set_display` (digit = byte - '0',
  64-bit wrap-around, first byte 0x00 / 0xFF special cases), `cob_decimal_set_packed`, big-endian COMP.
- Arithmetic: `BigDecimal` used purely as (unscaled integer, scale); no `double` anywhere. Division is
  `cob_decimal_div` (38 extra digits, truncated), ROUNDED is half away from zero, storing is
  `cob_decimal_get_field` (truncate toward zero, SIZE ERROR keeps the target, without it high-order digits are
  dropped; division by zero leaves the target unchanged; "-0" is stored when a negative value loses all digits).
- Comparison = `cob_cmp`; class tests = `cob_is_numeric` / `cob_is_alpha`; DISPLAY = `pretty_display_numeric`;
  ACCEPT = `cob_accept` (8191-byte chunks, EOF -> one space, 0x03 -> exit code 2 with stdout kept).
- STRING / UNSTRING / INSPECT = `strings.c`, including the mark-offset behaviour of INSPECT CONVERTING.
- LINE SEQUENTIAL files under `workDir`: status 00/10/35/37/41/42/46/47/48; without FILE STATUS an error other
  than a handled AT END ends the run with exit code 1 (libcob's message goes to stderr, not compared).
- Initial storage: numeric items zero, others spaces, numeric-edited = ZERO moved in, FD record areas NUL,
  items under REDEFINES untouched; INITIALIZE skips FILLER.

## Known deviations from cobc

1. **Subscripts / reference modification outside the record.** cobc (no `-debug`) reads or writes neighbouring
   memory; the Java program throws `ArrayIndexOutOfBoundsException` out of `run` (or, if the address is still
   inside the same 01 record, behaves like cobc). Example: `MOVE X TO T(IDX)` with `IDX = 0`.
2. **Fatal runtime errors**: only the exit code (1) and the stdout produced so far are reproduced; the text
   libcob prints on stderr is not identical.
3. **Division by zero inside a condition** (`IF A / B > 1` with B = 0): treated as 0; not checked against cobc.
4. **`FUNCTION MOD` / `REM`** are computed exactly; cobc routes the result through an intermediate field, so
   results beyond its capacity (more than 18 integer digits) could differ. A zero divisor gives 0.
5. **Optimised compare / add paths on invalid data.** cobc compiles some comparisons of DISPLAY items with
   integers to `cob_cmp_numdisp` and same-picture unsigned comparisons to `memcmp`; the runtime always uses
   the general routines. Identical for valid data; for non-digit bytes results may differ (e.g. a field holding
   `"1 2"` compared with `102`). No disagreement was found in the garbage-input tests of the dev corpus.
6. Index-names start at 1 (not checked against cobc for use before SET).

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
