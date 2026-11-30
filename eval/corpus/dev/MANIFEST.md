# Dev corpus (development set)

Twelve original business-style COBOL programs (MIT) inside the subset of `docs/COBOL_SUBSET.md`, used to develop and tune the migration verifier. The held-out set lives in `../heldout/`.

Reference behaviour is always the binary built by GnuCOBOL 3.1.2 with plain `cobc -x NAME.cob`. Every `expected.*` file was produced by `./regen_expected.sh` from those binaries; `./regen_expected.sh --check` rebuilds and compares.

Each program directory: `NAME.cob`, `README.md`, `sample/` and `samples_extra/<n>/`, each holding `stdin.txt`, optional `files/` (input files, copied into the working directory), `expected.stdout`, `expected.rc`, and `expected.files/` when the program wrote files. Sample data is bytes; Japanese text is Shift-JIS (cp932), not UTF-8.

| Program | Lines | I/O | Cases | Pitfalls |
|---|---|---|---|---|
| PAYROLL | 203 | stdin | 4 | COMP-3 decimals; ROUNDED (pension, gross) vs truncation (tax); ON SIZE ERROR on gross; silent wrap of TOTAL GROSS at 999,999.99; signed net pay with floating `-` edit and raw signed DISPLAY; EVALUATE with THRU and ALSO; 88-levels; REDEFINES of validated text as numeric; decimal intermediate in `ot / hours * 100`; edited pictures `Z , . - $`. |
| INTEREST | 164 | stdin | 3 | COMP-3 with V; ROUNDED vs truncation accumulated over up to 600 periods; stored period rate truncated to 6 decimals vs full-precision expression; ON SIZE ERROR (balance overflow, 72/rate); silent high-order truncation (MOVE into `9(5)V99`); `+` floating edit; 88-levels; VARYING loop. |
| INVOICE | 232 | both | 6 | ROUNDED vs truncation vs round-up via DIVIDE ... REMAINDER; per-line vs per-total rounding difference (signed, `-` edit); COMP-3; ON SIZE ERROR / NOT ON SIZE ERROR; SJIS name cut from 16 to 12 bytes (can split a double-byte character); OCCURS table; `*` check-protect and `Z ,` edits; group record WRITE FROM; file read loop with AT END, FILE STATUS. |
| INVUPD | 239 | files | 4 | REDEFINES (two layouts of one record area); group MOVE of a table entry to a shorter record; OCCURS with VARYING search; EVALUATE ... ALSO with THRU; signed work fields and `+` edit, raw signed DISPLAY; 6-byte vs 4-byte alphanumeric comparison (space padding); silent wrap of the 5-digit UNITS MOVED counter; alphanumeric-to-numeric MOVE; 88 on a table element; two input files, one output file. |
| BANKBAT | 174 | stdin | 5 | `S9(7)V99 SIGN LEADING SEPARATE` balance displayed raw; `CR`, `DB`, `$`, `+` edits; PERFORM THRU with GO TO and paragraph fall-through; ROUNDED credit interest vs truncation toward zero of negative debit interest; ON SIZE ERROR (reject or waive); silent wrap of DEPOSITS total; 88-levels. |
| GRADES | 186 | stdin | 4 | OCCURS table, nested VARYING, group swap; EVALUATE with THRU; DIVIDE ... REMAINDER; ROUNDED vs truncated average; decimal intermediate in `pass / count * 100`; JUSTIFIED RIGHT move that drops left bytes (can split an SJIS character); numeric-to-alphanumeric MOVE (left aligned, padded); reference modification with variable length; INSPECT REPLACING LEADING; 88 on table element. |
| LOANAMT | 180 | stdin | 5 | COMP-3 with up to 9 decimals; ROUNDED everywhere vs a truncated stored monthly rate (difference printed with `+` edit); DIVIDE ... REMAINDER with decimals; ON SIZE ERROR on payment; `PERFORM n TIMES` power loop; out-of-line PERFORM VARYING; signed principal part with trailing `-` edit; DISPLAY of `V9(6)` and COMP-3 items. |
| ADDRFMT | 183 | files | 4 | UNSTRING (TALLYING, POINTER), STRING (DELIMITED BY SPACE / two spaces / SIZE, POINTER, ON OVERFLOW), INSPECT (REPLACING, CONVERTING, TALLYING); JUSTIFIED RIGHT receiving field; reference modification; SJIS truncation by MOVE (20 to 14 bytes) and by STRING overflow (32-byte line), both able to split a character; alphanumeric comparison of different lengths; PERFORM THRU with GO TO and fall-through; line-sequential output strips trailing spaces. |
| CURRCONV | 182 | stdin | 3 | Table built by REDEFINES over VALUE literals; OCCURS + VARYING lookup; 5-byte vs 3-byte alphanumeric comparison; COMP-3 with 4 and 6 decimals; ROUNDED vs truncation at three scales; EVALUATE ... ALSO; ON SIZE ERROR; decimal intermediate in `x / 10000 * 15`; truncation when adding a V9(4) value to an integer total; `Z , .` edits; INSPECT CONVERTING on a reference-modified group. |
| DATECHK | 186 | stdin | 3 | REDEFINES of a text date as numeric parts and of literals as OCCURS tables; DIVIDE ... REMAINDER (leap test, weeks/days); integer quotients via separate DIVIDE statements where one COMPUTE would keep fractions; signed difference shown raw and with `+` edit; signed-to-unsigned MOVE (absolute value); EVALUATE TRUE ALSO TRUE and value ALSO THRU; 88 with THRU; FUNCTION MOD. |
| PRICETBL | 178 | stdin | 3 | Two-dimensional OCCURS over REDEFINES; descending VARYING; EVALUATE value ALSO range (THRU); PERFORM THRU with several GO TO and fall-through paragraphs; reference modification; alphanumeric-to-numeric MOVE; ROUNDED discount vs truncated unit price (4 decimals); ON SIZE ERROR on MULTIPLY; `$` floating and `*` check-protect edits. |
| SALESRPT | 200 | files | 5 | `SIGN LEADING SEPARATE` input via REDEFINES; edited pictures `Z , . - + $ * CR DB`; silent wrap of the region subtotal (`S9(6)V99`) vs ON SIZE ERROR on the grand total; ROUNDED commission; alphanumeric `<` for sequence check; PERFORM THRU, GO TO, fall-through; STRING; INSPECT on a reference-modified field; group records with VALUE and WRITE FROM; AT END read loop. |

## Pitfall coverage

| Pitfall | Programs |
|---|---|
| Fixed-point decimals (V, COMP-3) | PAYROLL INTEREST INVOICE LOANAMT CURRCONV PRICETBL SALESRPT |
| ROUNDED vs truncation | PAYROLL INTEREST INVOICE BANKBAT GRADES LOANAMT CURRCONV PRICETBL |
| ON SIZE ERROR | PAYROLL INTEREST INVOICE BANKBAT LOANAMT CURRCONV PRICETBL SALESRPT |
| Silent high-order truncation (no SIZE ERROR) | PAYROLL INTEREST INVUPD BANKBAT SALESRPT |
| Signed fields and sign display | PAYROLL INVUPD BANKBAT DATECHK LOANAMT SALESRPT |
| MOVE truncation/padding, numeric/alphanumeric, JUSTIFIED | GRADES ADDRFMT INVUPD PRICETBL DATECHK INVOICE |
| Numeric-edited pictures | all 12 (CR/DB: BANKBAT SALESRPT; $: PAYROLL BANKBAT PRICETBL SALESRPT; *: INVOICE PRICETBL SALESRPT; +: INTEREST INVUPD BANKBAT LOANAMT DATECHK SALESRPT) |
| Group moves and REDEFINES | INVUPD GRADES CURRCONV DATECHK PRICETBL SALESRPT INVOICE |
| OCCURS tables, subscripts, VARYING | INVOICE INVUPD GRADES CURRCONV DATECHK PRICETBL |
| EVALUATE with THRU / ALSO | PAYROLL INVUPD GRADES CURRCONV DATECHK PRICETBL |
| 88-levels | all 12 |
| STRING / UNSTRING / INSPECT | ADDRFMT SALESRPT GRADES CURRCONV |
| Reference modification | GRADES ADDRFMT PRICETBL SALESRPT CURRCONV (and the END test in every stdin program) |
| DIVIDE with REMAINDER | INVOICE GRADES LOANAMT DATECHK |
| Integer vs decimal intermediates in COMPUTE | PAYROLL INTEREST GRADES LOANAMT CURRCONV DATECHK |
| Alphanumeric comparison of different lengths | INVUPD ADDRFMT CURRCONV |
| PERFORM THRU, fall-through, GO TO | BANKBAT ADDRFMT PRICETBL SALESRPT |
| LINE SEQUENTIAL read loop (AT END) and write | INVOICE INVUPD ADDRFMT SALESRPT |
| Shift-JIS bytes in PIC X (cut mid-character possible) | INVOICE ADDRFMT GRADES (INVUPD carries SJIS descriptions unchanged) |

## Input conventions shared by the stdin programs

- One ACCEPT per line into a `PIC X` group; numeric columns are tested with `IS NUMERIC` before use.
- Input ends at a line starting with `END`, at a blank line, or at end of input (ACCEPT then returns spaces), and every loop also has a fixed maximum line count, so the programs stop on any input.

## GnuCOBOL 3.1.2 behaviours the samples rely on (observed, not assumed)

- ACCEPT at end of input fills the field with spaces; it does not block and does not keep the old value.
- A line longer than the receiving field is cut and the rest of the line is dropped, but a line longer than 8191 bytes is delivered in 8191-byte pieces to successive ACCEPTs.
- A byte 0x03 in a line read by ACCEPT makes the runtime raise SIGINT: output so far is kept, `caught signal (signal SIGINT)` goes to stderr and the exit code is 2.
- LINE SEQUENTIAL READ pads short records with spaces, drops the excess of long records and strips a CR before the LF; WRITE strips trailing spaces (an all-space record becomes an empty line).
- OPEN INPUT on a missing file gives FILE STATUS 35.
