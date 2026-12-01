# COBOL IR reference (contract 4)

Single definition: `toride/migrate/cobol/ir.py`. This file explains it for backend authors.

```python
from toride.migrate.cobol import parse_file, parse_source, UnsupportedFeature, ParseError
prog = parse_file("x.cob")            # -> ir.Program
prog = parse_source(text, name="x")   # text: str, 1 char == 1 byte (latin-1)
```
`python -m toride.migrate.cobol.dump x.cob` prints the JSON (exit 2 = `UnsupportedFeature`, 1 = `ParseError`).

- Errors: `UnsupportedFeature(feature, line)` for anything outside docs/COBOL_SUBSET.md (never guessed, never dropped);
  `ParseError(message, line)` for source the front end cannot read. Both derive from `CobolError` and carry `.line`.
- Every node is a dataclass deriving from `ir.Node`. `node.kind` is the class name. `node.to_dict()` gives JSON-ready
  data with a `"kind"` key; `ir.from_dict(d)` / `Program.from_json(s)` rebuild it (round trip is exact).
  `ir.walk(node)` yields all nodes below a node.
- Names are upper case. Strings from literals are `str` with **one character per byte** (source read as latin-1):
  encode with `.encode("latin-1")` to get the bytes that go into storage.
- `line` is the 1-based source line of the statement's verb (for diagnostics and coverage). Every statement has it.

## 1. Program

| field | meaning |
|---|---|
| `program_id`, `source_name` | PROGRAM-ID (upper case), file base name |
| `files: [FileDef]` | SELECT + FD |
| `items: [DataItem]` | **all** data items, flat, `items[i].id == i`; tree via `parent` / `children` (ids) |
| `records: [id]` | the 01/77 items that own a byte buffer (allocate `storage_length` bytes each) |
| `return_code: id` | the synthetic `RETURN-CODE` item (always present, last item, `section == "SPECIAL"`, `PIC S9(9) COMP`, 4 bytes). `MOVE n TO RETURN-CODE` is an ordinary Move to it. Exit code of `StopRun` without `returning` = its value |
| `sections: [Section]` | procedure division in source order |
| `ir_version` | 1 |

`Section(name|None, paragraphs, line)` — `name None` = code not inside any SECTION (at most one, first).
`Paragraph(name|None, sentences, line)` — `name None` = statements before the first paragraph name of that section.
`Sentence(statements, line)` — statements up to a period. `Paragraph.statements` (Python property, not serialised)
flattens the sentences. Sentences only matter for `NextSentence`, which transfers control to the start of the next
`Sentence` (falling into the next paragraph if it was the last one).
Empty unnamed paragraphs/sections are removed; empty named paragraphs (`P-EXIT.` followed by nothing) are kept.
Control falls through from one paragraph/section to the next in list order; the program ends (like STOP RUN) after the last.

`FileDef(name, assign, assign_item, organization, optional, status, records, record_length, line)`
- `assign`: literal from `ASSIGN TO "NAME.DAT"`; for `ASSIGN TO WORD` (not a data item) the word itself. `assign_item` is always `None` in v1 (dynamic names raise UnsupportedFeature).
- `organization`: `"LINE SEQUENTIAL"` or `"SEQUENTIAL"` (default when the clause is absent — record sequential; the subset only promises LINE SEQUENTIAL). INDEXED/RELATIVE raise.
- `status`: `Ref` to the FILE STATUS item or `None`. `records`: ids of the FD's 01 records. `record_length`: max of their lengths.

## 2. Data items and the byte-buffer model

One `bytearray` per id in `Program.records`. Every item is a window `(record, offset, length)` into its record's buffer.

| field | meaning |
|---|---|
| `id`, `level`, `name`, `is_filler` | `name == "FILLER"` for unnamed/FILLER items (`is_filler` true) |
| `section` | `WORKING-STORAGE`, `FILE`, or `SPECIAL` (RETURN-CODE) |
| `parent`, `children` | ids; children in source order (88 levels are *not* children, see `conditions`) |
| `record` | id of the buffer-owning root (see REDEFINES / FD notes) |
| `category` | `group`, `numeric`, `alphanumeric`, `alphabetic`, `numeric-edited`, `alphanumeric-edited` |
| `pic`, `pic_expanded` | as written (upper case) / with `(n)` expanded: `S9(3)V99` -> `S999V99`, `Z(3),ZZ9.99CR` -> `ZZZ,ZZ9.99CR`. `None` for groups |
| `digits`, `scale`, `signed` | numeric: count of `9`, digits after `V`, has `S`. numeric-edited: digit positions (`9 Z *` plus all but the first of a floating `+ - $` string), those right of `.`/`V`, and whether the picture has `+ - CR DB` |
| `sign_leading`, `sign_separate` | SIGN clause (own or inherited from a group); only ever true on signed numeric DISPLAY items. Default = trailing, not separate (sign overpunched in the last digit byte) |
| `usage` | `DISPLAY`, `COMP` (also BINARY/COMP-4; big-endian two's complement, truncated to the PIC digits), `COMP-3` (also PACKED-DECIMAL). Group USAGE is pushed down to the elementary numeric items; groups themselves and all non-numeric items are `DISPLAY` |
| `offset`, `length` | bytes from the start of the record buffer of the **first** occurrence; byte length of **one** occurrence |
| `occurs`, `dims`, `indexes`, `keys` | see OCCURS |
| `redefines` | id of the redefined item (always the original, never another redefiner) or `None` |
| `value` | `NumLit`, `StrLit`, `Figurative` or `None` (VALUE clause; allowed on groups too) |
| `justified_right`, `blank_when_zero` | JUSTIFIED RIGHT, BLANK WHEN ZERO |
| `conditions: [ConditionName]` | the 88 levels under this item: `ConditionName(name, values: [ValueRange(low, high|None)], line)`; lows/highs are literals/figuratives |
| `storage_length` | roots listed in `Program.records` only: bytes to allocate (0 elsewhere) |
| `file` | 01 records of an FD: the file name; else `None` |

Sizes (checked against cobc 3.1.2 in `tests/migrate/cobol/test_layout.py`):
- DISPLAY: one byte per picture position (`V` and `S` take none; `CR`/`DB` two); `SIGN ... SEPARATE` adds 1.
- COMP: **1–2 digits = 1 byte, 3–4 = 2, 5–9 = 4, 10–18 = 8** (GnuCOBOL default `binary-size: 1-2-4-8`; this is what the compiler does, not the 2/4/8 rule of other dialects).
- COMP-3: `digits // 2 + 1`.
- group: sum of the children (each times its OCCURS), skipping children that REDEFINE.

**OCCURS.** `occurs` is the count on the item itself (0 = none). `dims` lists every OCCURS that applies to the item,
outermost first, including its own: `Dim(count, stride, item)`. A reference carries exactly `len(dims)` subscripts
(1-based) and its address is

    record_buffer[ offset + sum((sub[i] - 1) * dims[i].stride) : ... + length ]

`stride` is the length of one occurrence of the item carrying that OCCURS. Maximum two dimensions (more raises).
`indexes` are the INDEXED BY names declared on the item; `keys: [SortKey(item, name, ascending)]` come from
ASCENDING/DESCENDING KEY (needed by SEARCH ALL).
Index-names are not data items: they appear as `IndexRef(name, table)` and hold an occurrence number (1-based integer);
give each one an integer variable. A subscript written with an index (`T(IDX)`, `T(IDX + 1)`) is just an expression.

**REDEFINES.** The redefining item has the same `offset` as its target and does not advance the layout; its
children are laid out from there. Nothing else is special: it is another window on the same bytes.
For a level-01 REDEFINES the redefiner's `record` is the target's root, it is not in `Program.records`, and the
root's `storage_length` covers the larger of the two.

**FD with several 01 records.** They share one record area: all of them have `record` = the first 01 (only that one
is in `Program.records`; `storage_length` = longest), each starts at offset 0, `redefines` stays `None`.

**Initial contents** (backend's job, IR only gives `value`): GnuCOBOL initialises items without VALUE by category
(numeric zero, others spaces) and applies VALUE; items under REDEFINES are not initialised.

## 3. Operands and expressions

| node | fields |
|---|---|
| `NumLit(value, digits, scale, signed)` | exact decimal text (`"-12.50"`); `signed` = a `+`/`-` was written. Unary sign on a literal is folded in |
| `StrLit(value)` | alphanumeric literal (quotes removed, doubled quotes undone, `X"4142"` decoded) |
| `Figurative(name, literal)` | `ZERO`, `SPACE`, `HIGH-VALUE`, `LOW-VALUE`, `QUOTE` (plural spellings normalised), or `ALL` with `literal` = the repeated string. `ALL SPACES` etc. becomes the plain figurative |
| `Ref(item, name, subscripts, refmod_start, refmod_length, line)` | data reference; qualification (`A OF B`) already resolved to `item`. `subscripts`: expressions, outermost first. Reference modification `X(s:l)`: `refmod_start` (1-based expr) and `refmod_length` (expr or `None` = to the end); both `None` when absent |
| `IndexRef(name, table)` | index-name; `table` = id of the item with the OCCURS |
| `BinOp(op, left, right)` | `+ - * / **` |
| `UnaryOp(op, operand)` | `-` only (unary `+` is dropped) |
| `FuncCall(name, args, line)` | intrinsic function, see below |

Precedence as compiled by cobc: unary minus binds tightest (`- 3 ** 2` = 9), then `**` (right-associative:
`2 ** 3 ** 2` = 512), then `* /`, then `+ -` (left). Parentheses are not kept; the tree is the grouping.

Functions (others raise): `LENGTH` (also from `LENGTH OF x` and `BYTE-LENGTH`; the argument may be a table
element written without subscripts — then `subscripts` is empty although `dims` is not; this is the only place
besides `Search.table` where that happens), `UPPER-CASE`, `LOWER-CASE`, `REVERSE`, `TRIM` (args `[x]` or
`[x, StrLit("LEADING"|"TRAILING")]`), `MOD`, `REM` (2 args), `INTEGER`, `INTEGER-PART`, `ABS`, `NUMVAL` (1 arg),
`MAX`, `MIN` (1+ args).

Where a statement field holds an "operand" (MOVE source, DISPLAY item, ADD operand, ...) it is one of
NumLit / StrLit / Figurative / Ref / IndexRef / FuncCall — never a BinOp. Full expressions occur in COMPUTE,
conditions, subscripts, reference modification, function arguments and EVALUATE subjects/objects.

## 4. Conditions

| node | fields |
|---|---|
| `Relation(op, left, right)` | op in `= <> < > <= >=`. Word forms (`GREATER THAN OR EQUAL TO` ...) and `NOT` before the operator are normalised (`NOT <` -> `>=`, `NOT =` -> `<>`). Operands are expressions |
| `ClassCond(operand, cls, negated)` | `NUMERIC`, `ALPHABETIC`, `ALPHABETIC-LOWER`, `ALPHABETIC-UPPER` |
| `SignCond(operand, sign, negated)` | `POSITIVE`, `NEGATIVE`, `ZERO` (`X IS ZERO`; `X = ZERO` is a Relation with a Figurative) |
| `CondNameRef(item, index, name, subscripts, line)` | 88-level test: true iff item `item` (with `subscripts`) matches one of `items[item].conditions[index].values` |
| `And(operands)`, `Or(operands)` | n-ary (2+), evaluate left to right |
| `Not(operand)` | |

**Abbreviated combined conditions are expanded.** Backends never see an implied subject or operator:
`A = 1 OR 2` -> `Or[A = 1, A = 2]`; `A > B AND < C` -> `And[A > B, A < C]`;
`A NOT = 2 AND 3` -> `And[A <> 2, A <> 3]` (the NOT belongs to the operator and is carried);
`A = 1 AND NOT B` -> `And[A = 1, Not(A = B)]` (NOT without an operator is a logical NOT);
`A = 2 OR NOT > 0` -> `Or[A = 2, A <= 0]`. All four were checked against cobc. The subject node is *shared by
copy semantics only in JSON*: in memory the same `Ref` object may appear in several Relations — do not mutate nodes.
Not supported: abbreviation across parentheses (`A = (1 OR 2)`) -> ParseError.
Class and sign conditions never become the implied subject (`A IS ZERO OR B` is a ParseError here; cobc itself
rejects some of these forms). `tests/migrate/cobol/test_cobol_oracle.py` compiles 34 conditions with cobc, runs
them for 14 value combinations and checks that the expanded IR evaluates to the same truth values.

## 5. Statements

All have `line`. Lists named `on_*`/`not_*`/`at_end`/`else_`/`other` are `None` when the phrase is absent and a
(possibly empty) statement list when present.

| node | fields / meaning |
|---|---|
| `Move(source, targets)` | `targets: [Ref]`. Group moves, figuratives and refmod are just operand/Ref variants |
| `Initialize(targets)` | plain INITIALIZE only |
| `SetCondition(conditions: [CondNameRef])` | `SET c ... TO TRUE`: move the first value of each 88 to its parent |
| `SetIndex(targets, op, value)` | `op`: `TO` / `UP` / `DOWN` (BY). targets: `IndexRef` or `Ref` |
| `Add(operands, targets, giving)` | `giving=False`: `ADD a b TO t1 t2` — each target += sum(operands). `giving=True`: each target = sum(operands) (the operand after TO in `ADD a TO b GIVING c` is already appended to `operands`) |
| `Subtract(operands, minuend, targets, giving)` | `giving=False`: each target -= sum(operands) (`minuend None`). `giving=True`: target = minuend - sum(operands) |
| `Multiply(left, right, targets, giving)` | `giving=False`: `MULTIPLY a BY t...` — target = target * left (`right None`). `giving=True`: target = left * right |
| `Divide(dividend, divisor, targets, giving, remainder)` | `giving=False`: `DIVIDE a INTO t...` — target = target / divisor (`dividend None`). `giving=True`: target = dividend / divisor (both `INTO` and `BY` forms are normalised to dividend/divisor). `remainder: Ref|None` (GIVING with one target only) |
| `Compute(targets, expr)` | |
| ↳ all five | `targets: [ArithTarget(ref, rounded)]`; `on_size_error`, `not_on_size_error` |
| `If(cond, then, else_)` | a `NEXT SENTENCE` branch is `[NextSentence]` |
| `Evaluate(subjects, whens, other)` | see below |
| `Perform(target, thru, body, times, until, test_after, varying)` | out-of-line: `target: ProcRef` (+ `thru`), `body None`. Inline: `target None`, `body` list. At most one of `times` (operand), `until` (condition), `varying` non-empty. `test_after` = WITH TEST AFTER (applies to until/varying). `varying: [VaryClause(var, start, step, until)]`, `[0]` is the VARYING, the rest are AFTER clauses (inner loops); `step` defaults to `NumLit 1` |
| `GoTo(target: ProcRef)` | |
| `Exit(what)` | `EXIT` (no-op), `PARAGRAPH`, `SECTION`, `PERFORM`, `PERFORM CYCLE`, `PROGRAM` (no-op in a main program) |
| `Continue()`, `NextSentence()` | |
| `StopRun(returning)` | STOP RUN and GOBACK. `returning`: operand or `None` (then exit code = RETURN-CODE) |
| `Display(items, no_advancing, upon)` | `upon`: `STDOUT` or `STDERR` |
| `Accept(target: Ref)` | one line from stdin (`FROM CONSOLE/SYSIN` accepted; DATE/TIME/... raise) |
| `StringStmt(sources, into, pointer, on_overflow, not_on_overflow)` | `sources: [StringSource(value, delimiter)]`, `delimiter None` = SIZE. `a b DELIMITED BY x` gives both a and b the delimiter x; sources with no DELIMITED phrase at all get `None` |
| `Unstring(source, delimiters, intos, pointer, tallying, on_overflow, not_on_overflow)` | `delimiters: [UnstringDelim(value, all)]` (empty = no DELIMITED BY); `intos: [UnstringInto(target, delimiter_in, count_in)]` |
| `Inspect(target, tallying, replacing, converting)` | `tallying: [InspectTally(counter, mode, value, bound)]`, mode `CHARACTERS` (value `None`) / `ALL` / `LEADING` / `TRAILING`; `replacing: [InspectReplace(mode, value, by, bound)]`, mode `CHARACTERS` / `ALL` / `LEADING` / `FIRST` / `TRAILING`; `converting: InspectConvert(source, to, bound)` or `None`. `bound: InspectBound(before, after)` (operands or `None`). One entry per compared value, in source order: `FOR ALL "A" "B"` gives two `ALL` entries. TALLYING and REPLACING may both be present (tally first) |
| `Open(files: [OpenSpec(mode, file)])` | mode `INPUT` / `OUTPUT` / `EXTEND`, source order |
| `Read(file, into, at_end, not_at_end)` | |
| `Write(file, record: Ref, from_)` | `file` is derived from the record. `record.item` may be any of the FD's 01s; write that record's `length` bytes |
| `Close(files: [name])` | |
| `Search(table: Ref, all, varying, at_end, whens)` | `table` has no subscripts; its item has `occurs` and `indexes` (first index is the search index). `whens: [SearchWhen(cond, body)]`; `all=True` (SEARCH ALL) has exactly one. `varying`: `Ref`/`IndexRef` or `None` |

`ProcRef(name, is_section, section)`: `is_section` true -> `name` is a section; otherwise a paragraph, and
`section` is the name of the section containing it (`None` if outside sections). Duplicate paragraph names in
different sections resolve to the one in the current section, or need `P OF S`.
PERFORM of a section runs all its paragraphs; PERFORM A THRU B runs from A through the end of B in source order.

**Evaluate.** `subjects: [EvalSubject(mode, value)]`, mode `expr` (value = expression), `cond` (value = condition),
`true`, `false`. `whens: [WhenClause(alternatives, body, line)]`: consecutive `WHEN`s without statements between
them are merged into one clause; `alternatives[i]` is one WHEN = a list with exactly one `WhenObject` per subject.
`WhenObject(mode, value, high, negated)`:
- `any` — ANY; `true` / `false` — literal TRUE/FALSE (compare with the subject's truth value);
- `cond` — a condition in `value` (subject mode is `true`/`false`/`cond`): matches when its truth value equals the subject's;
- `value` — expression `value`, optional THRU bound `high`, `negated` for a leading NOT (subject mode `expr`).
`other`: WHEN OTHER body or `None`. The first matching clause runs, then control leaves the EVALUATE.

## 6. Normalised vs. raw

Normalised: case (upper), figurative spellings, relational operators and NOT, abbreviated conditions, qualification,
USAGE synonyms, group USAGE/SIGN inheritance, `THROUGH`=`THRU`, optional noise words, arithmetic statement forms,
STRING delimiter sharing, period-terminated vs END-xxx scopes (both give the same nested lists), `LENGTH OF`.
Left raw (backend/runtime decides): all run-time semantics — MOVE rules, truncation, rounding, intermediate
precision, sign encoding, comparison rules (numeric vs alphanumeric), INITIALIZE, de-editing, file status values,
line-sequential padding/trimming, DISPLAY formatting. Ask cobc, not this document.

## 7. What raises UnsupportedFeature

Explicitly rejected: COPY / REPLACE (anywhere), CALL, SORT, MERGE, ALTER, REWRITE/DELETE/START, DECLARATIVES, SPECIAL-NAMES/
REPOSITORY entries, LINKAGE/LOCAL-STORAGE/SCREEN/REPORT sections, PROCEDURE DIVISION USING, levels 66/78,
USAGE COMP-1/2/5/INDEX/POINTER/..., SYNC, EXTERNAL/GLOBAL, PIC `P`, >18 digits, OCCURS DEPENDING ON, >2 table
dimensions, INDEXED/RELATIVE files, ASSIGN TO a data item, SD, RECORD VARYING, MOVE/ADD/SUBTRACT CORRESPONDING,
INITIALIZE REPLACING, SET ... TO FALSE / ADDRESS, GO TO DEPENDING, STOP literal, ROUNDED MODE, PERFORM FOREVER /
UNTIL EXIT, ACCEPT FROM DATE/TIME/..., DISPLAY UPON other devices, WRITE ADVANCING, OPEN I-O, READ KEY/INVALID KEY,
functions outside the list above, national/zero-terminated literals, compiler directives, several programs in one file,
all-numeric paragraph names, partial conditions in WHEN (`WHEN > 5`).
