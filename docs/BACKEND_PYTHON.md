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

## Runtime（2026-12-01 にクリーンルームで書き直し、MIT）

`toride/migrate/runtime/python/toride_rt.py` は、GnuCOBOL / libcob のソースも、それまでの実装（libcob から移植していたもの）も見ない担当が、
COBOL の規格と cobc 3.1.2 の観測だけから書き直した（[DECISIONS.md](DECISIONS.md)、[CLEANROOM_SPEC.md](CLEANROOM_SPEC.md)、
プルリクエスト #4）。以前この節にあった「libcob からの移植」という説明と、cobc と合わない場面の一覧は、古い実装のものなので消した。

- 規則の根拠: ファイル内の "observed" のコメントと [LOG.md](LOG.md) の「クリーンルーム書き直し（2 回目）」
- 動作の確かめ方: cobc と出力を突き合わせる差分テスト（`tests/migrate/backend_python/`）と、指標 1（[RESULTS.md](RESULTS.md)。書き直し後も 4 条件すべて 12/12）
- cobc と合わない場面が見つかったら、ここではなくテストとファイル内のコメントに書く

## Verification (what was actually run — 書き直し前の実装での記録。書き直し後の数字は RESULTS.md)

- 12 dev programs × 49 sample cases: all identical (stdout, exit code, files).
- Oracle programs compiled with cobc and compared with their translation: arithmetic (random pictures/usages,
  all verbs, ROUNDED, SIZE ERROR, GIVING edited), MOVE over 33 sources × 20 targets incl. invalid digits, 68 edited
  pictures with de-editing, 54 operand pairs × 3 relations + class/sign/88/EVALUATE, STRING/UNSTRING/INSPECT and
  functions, control flow, file status sequences, ACCEPT edge cases.
- Garbage stdin/files derived from the samples, 200 per program by default (`TORIDE_SWEEP=n` adds more everywhere).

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
