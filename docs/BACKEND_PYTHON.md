# COBOL → Python back end (rule based)

Code: `toride/migrate/backends/python/gen.py` (generator), `toride/migrate/runtime/python/toride_rt.py` (runtime,
one stdlib-only file copied next to every generated program). Tests: `tests/migrate/backend_python/`.
The reference is always the binary built by GnuCOBOL 3.1.2 (`cobc -x`); every rule below was observed on it.

```python
from toride.migrate.backends.python import generate, translate_file
path = translate_file("X.cob", "out")      # out/x.py + out/toride_rt.py
path = generate(ir_program, "out", module_name=None)
```
CLI: `python -m toride.migrate.backends.python X.cob -o out` (exit 2 = `UnsupportedFeature`, 1 = other front-end error).

## Translation scheme

- One class `Program` per COBOL program. `__init__` allocates one `bytearray` per level-01 record and one
  `rt.Field(buffer, offset, length, category, digits, scale, signed, usage, …)` per named item. The initial bytes of
  each record are computed at generation time **by the runtime itself** (VALUE clauses, default contents) and emitted
  as a bytes literal. Index-names are plain Python ints (start at 1). Nothing lives at module level except immutable
  literal constants, so `run()` calls share no state.
- One method per paragraph (plus one for unnamed leading code of a section). A method returns `None` (fall through
  to the next paragraph), `i >= 0` (GO TO paragraph `i`) or `-(i+1)` (control reached the end of paragraph `i`;
  used by EXIT SECTION).
- `_perform(first, last)` is the dispatch loop. Like cobc's perform stack, a PERFORM returns only when control runs
  off the end of paragraph `last` *in that activation*; a GO TO out of the range simply continues there (and the
  range is left if control later comes back to its end). Running off the last paragraph ends the program.
  Out-of-line PERFORM = one call of `_perform`; inline PERFORM = a Python loop inside the method (so GO TO, EXIT
  PARAGRAPH and STOP RUN work from any nesting depth). EXIT PERFORM / CYCLE = `break` / `continue`.
  PERFORM VARYING … AFTER … tests the conditions from the outermost inwards after stepping (order observed with cobc).
- STOP RUN / GOBACK raise `rt.StopRun`; NEXT SENTENCE raises `rt.NextSentence`, caught at the end of its sentence.
- Every statement is emitted under a `# line N: <COBOL source line>` comment. Arithmetic is written with Python
  operators on `rt.Dec` (`self.A.dec() * K_100.d / …`) followed by `rt.store(target, value, rounded, keep)`.
- Contract 3: `run(stdin, stdout, workdir) -> int`, `sys.exit` only under `__main__`, files only below `workdir`
  (a file name that is absolute or contains `..` is refused at generation time and checked again at OPEN).

## Runtime design (`toride_rt.py`)

- **Dec** mirrors libcob's `cob_decimal` (integer value + scale; never float). `+ - *` exact; `/` keeps 38 extra
  digits and truncates; `**` only for integer exponents; division by zero gives a not-a-number that leaves the
  target unchanged and raises the size error. `store` = `cob_decimal_get_field`: ROUNDED is half away from zero,
  otherwise truncation toward zero; on overflow the target is unchanged if the statement has [NOT] ON SIZE ERROR,
  else the high-order digits are dropped (also for COMP: modulo 10^digits); a negative result truncated to zero
  keeps its negative sign in storage (`0000p`), as cobc does.
- **Storage formats**: DISPLAY with the sign overpunched as `p`–`y` (0x70+digit) on the last (or first) byte, SIGN
  SEPARATE `+`/`-`; COMP big-endian two's complement of 1/2/4/8 bytes; COMP-3 with sign nibble C/D (F unsigned).
- **MOVE** is a port of libcob's `cob_move` family working on bytes, so that invalid data behaves the same:
  DISPLAY→DISPLAY copies digit bytes (space/NUL become `0`), alphanumeric→numeric is `cob_move_alphanum_to_display`
  (sign, decimal point, 36-digit/scale-18 intermediate for COMP/COMP-3/edited targets, all-zero result on a bad
  character), numeric editing (`Z * , . + - CR DB $ B 0 /`, floating strings, BLANK WHEN ZERO) and de-editing,
  JUSTIFIED RIGHT, group moves as raw bytes, figurative constants and `ALL "x"`.
- **Reads have side effects where libcob has them**: an invalid overpunch byte is replaced by `0` and a separate
  sign byte that is not `-` becomes `+` whenever the item is read as a number.
- **Comparisons**: numeric vs numeric through `Dec`; `item <op> integer` on an integer DISPLAY item uses
  `cob_cmp_numdisp` (reads `byte - '0'` without skipping); two unsigned DISPLAY items with the same picture are
  compared as bytes; an integer item on the right is read with `cob_get_llint`; everything else is the
  alphanumeric comparison with space padding. All four paths differ only for non-digit data, and they differ in cobc too.
- **DISPLAY** of a numeric item = editing with `[+]9…9[.9…9]` (sign trailing for SIGN TRAILING SEPARATE); NUL bytes
  of a numeric item are not written. **ACCEPT** reads one line (max 8191 bytes per call, rest left for the next
  ACCEPT), end of input / empty line → spaces, 0x03 → the run ends with exit code 2 (libcob raises SIGINT).
- **LINE SEQUENTIAL files**: READ drops every CR, pads/cuts to the record, a last line without LF is a record;
  WRITE strips trailing spaces; record areas start as NUL bytes. Status 00 10 30 35 37 41 42 46 47 48. Without FILE
  STATUS any status ≥ 10 that is not handled by AT END ends the program with exit code 1 (files closed, output kept).
- STRING / UNSTRING / INSPECT are ports of libcob's `strings.c`; intrinsic functions use exact decimals.

## Verification (what was actually run)

- 12 dev programs × 49 sample cases: all identical (stdout, exit code, files).
- Oracle programs compiled with cobc and compared with their translation: arithmetic (random pictures/usages,
  all verbs, ROUNDED, SIZE ERROR, GIVING edited), MOVE over 33 sources × 20 targets incl. invalid digits, 68 edited
  pictures with de-editing, 54 operand pairs × 3 relations + class/sign/88/EVALUATE, STRING/UNSTRING/INSPECT and
  functions, control flow, file status sequences, ACCEPT edge cases.
- Garbage stdin/files derived from the samples, 200 per program by default (`TORIDE_SWEEP=n` adds more everywhere).

## Known deviations from cobc

1. **Subscripts / reference modification outside the record.** cobc does not check and touches neighbouring memory.
   Inside the same record the translation uses the same wrong bytes; outside it reads NUL bytes and drops writes
   (`TE(7)` of a 3-entry table at the end of its record: cobc shows whatever follows in memory).
2. **Unbounded PERFORM recursion**: Python's recursion limit ends the run with exit code 139; cobc corrupts its
   perform stack after 255 levels (undefined).
3. **Huge exponentiation** (`9 ** 999999`): the run ends with exit code 1 instead of exhausting memory.
4. **ACCEPT/`0x03`**: the whole line containing 0x03 is consumed before the run ends (invisible: the run ends).
   Environment variables that remap file names (`DD_NAME`) are ignored.
5. **Invalid data in numeric items** is emulated for MOVE, arithmetic, comparison, DISPLAY and IS NUMERIC as far as
   the oracle tests cover (spaces, letters, NUL, 0xFF, bad sign bytes in DISPLAY items). Not emulated: 32-bit
   wrap-around in `cob_get_int` for garbage subscripts, invalid nibbles in COMP-3 arithmetic beyond `nibble` as digit.
6. **STDERR**: `DISPLAY … UPON SYSERR` goes to `sys.stderr`; libcob's own messages are not reproduced (stderr is
   not part of the comparison).
7. An internal error of the translation itself ends `run()` with exit code 70 and a traceback on stderr (never silently).

## Unsupported (raises `UnsupportedFeature`, nothing is written)

Everything the front end rejects (docs/IR.md §7), plus:
- SEARCH / SEARCH ALL.
- `**` with a non-integer exponent (libcob uses 2048-bit floats), and `**` with a **negative literal** exponent:
  `cob_decimal_pow` overwrites its exponent operand, which for a literal is cobc's shared constant, so every later
  use of that literal in the program computes with a corrupted value (observed: `(A / 7) ** -1` gives 0.98 after an
  earlier `** -1`). A negative exponent held in a data item works.
- DISPLAY / STRING / alphanumeric MOVE of a numeric intrinsic function (format depends on cobc's temporary fields);
  they are supported in arithmetic, in conditions and as source of a MOVE to a numeric item.
- MOVE of a non-digit alphanumeric *literal* to a numeric item (cobc compiles it with rules of its own:
  `MOVE "AB" TO PIC 9(3)` stores `0AB`), MOVE SPACE to a numeric item and MOVE of a non-integer numeric item to an
  alphanumeric item (both rejected by cobc), HIGH-VALUE/LOW-VALUE/QUOTE/ALL to COMP or COMP-3 items.
- INSPECT with both BEFORE and AFTER on one phrase (cobc applies them in source order; the IR does not keep it).
- Comparison of an arithmetic expression or a non-integer numeric item with a non-numeric operand, PERFORM WITH TEST
  AFTER VARYING … AFTER, DIVIDE … REMAINDER with several targets, WRITE of a subscripted record, non-LINE-SEQUENTIAL
  files, file names outside the working directory.

cobc quirks that *are* reproduced: `0 ** 0` = 1 with the size error raised; a fixed sign followed by a floating
currency sign (`-$$,$$9.99`) prints the picture's sign character whatever the value; check-protect `*` after the
decimal point prints `0`.
