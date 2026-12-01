# Held-out corpus

Twelve original business-style COBOL programs (MIT, written for this repository) used to
evaluate the COBOL -> Python/Java migration verifier. They stay inside `docs/COBOL_SUBSET.md`
and follow I/O contract 1 of `docs/DESIGN.md` (stdin via ACCEPT, LINE SEQUENTIAL files with
fixed names in the working directory, DISPLAY, RETURN-CODE). The reference behaviour is the
binary built by `cobc -x NAME.cob` (GnuCOBOL 3.1.2); every `expected.*` file was produced by
running that binary, never written by hand.

Per program: `NAME.cob`, `README.md`, `sample/` and `samples_extra/<n>/`, each holding
`stdin.txt`, optional `files/` (input files), `expected.stdout`, `expected.rc` and, when the
program writes files, `expected.files/`.

`./regen_expected.sh` rebuilds all programs and regenerates the expected outputs;
`./regen_expected.sh --check` rebuilds, re-runs and only compares.

| Program | Lines | I/O | Samples | Pitfalls |
|---|---|---|---|---|
| CHKDIGIT | 249 | stdin -> stdout | 4 | UNSTRING ... DELIMITED BY ALL SPACE TALLYING; INSPECT TALLYING/REPLACING; STRING of a numeric item; reference modification with computed start/length; single-character alphanumeric-to-numeric MOVEs and back; DIVIDE ... REMAINDER and FUNCTION MOD; weight table via REDEFINES; 88-level compared against a longer field; EVALUATE with stacked WHEN; sections with GO TO exit. |
| COMMCALC | 207 | file -> file + stdout | 4 | SIGN TRAILING/LEADING SEPARATE in file records; REDEFINES of record areas; bracket table via REDEFINES + OCCURS; COMP-3; ROUNDED vs truncation (clawback); division by zero caught by ON SIZE ERROR; guarded ADD vs unguarded ADD that silently wraps; `CR`/`DB` edits; EVALUATE THRU; sections; LINE SEQUENTIAL read/write. |
| INSPREM | 250 | stdin -> stdout | 4 | EVALUATE with ALSO and THRU; COMP-3 rates with three decimals; integer intermediate (cover / 1000 into an integer field); ROUNDED; ON SIZE ERROR used as a business rule; decimal-to-integer MOVE truncation of the instalment; signed adjustment with `+` edit; `$` floating and `*` check-protect edits; 88-levels with SET. |
| LOYALTY | 250 | stdin -> stdout | 4 | Shift-JIS names in PIC X(16): reference modification (1:10) and a 20-byte STRING label can cut a double-byte character in half; byte length != character count; date table via REDEFINES; leap year by DIVIDE ... REMAINDER; EVALUATE THRU on a signed item; truncation in COMPUTE (base * 1.5); DISPLAY of signed and unsigned zoned items; group/alphanumeric comparisons of different lengths; PERFORM THRU with GO TO exits. |
| PENSION | 200 | stdin -> stdout | 4 | COMP-3 with V99 and V9(8); a ROUNDED ledger next to a truncated one with the difference printed; ADD ... ON SIZE ERROR next to an unguarded ADD; integer truncation in COMPUTE (contribution * 1.025); DIVIDE ... REMAINDER; PERFORM n TIMES / VARYING with EXIT PERFORM; divide by zero via SIZE ERROR when the rate is 0; DISPLAY of an unedited COMP-3 item. |
| REFORMAT | 245 | file -> file + stdout | 4 | Shift-JIS name cut to 12 bytes by MOVE (possibly mid-character); UNSTRING DELIMITED BY with TALLYING; JUSTIFIED RIGHT receiving fields and INSPECT REPLACING LEADING for zero fill; REDEFINES alphanumeric as numeric; STRING to rebuild the postal code; SIGN TRAILING SEPARATE output; WRITE FROM a group; EVALUATE THRU; a PERFORM THRU range that falls through seven paragraphs with GO TO to the reject exit. |
| SALESAGG | 215 | file -> file + stdout | 4 | Control breaks with PERFORM THRU where a region change falls through the branch break into the region break; GO TO; group key comparison; `MISC`/`SVC` literals compared with a 5-byte field; signed zoned field written to a file (overpunched sign byte); trailing `-`, `CR` and `*` edits; DIVIDE ... ROUNDED ON SIZE ERROR; silent truncation of S9(9) totals; Shift-JIS branch name cut by (1:6); abbreviated combined conditions. |
| SHIPFEE | 203 | stdin -> stdout | 4 | 2-D OCCURS tariff through REDEFINES; OCCURS inside a REDEFINES of the input line; INSPECT CONVERTING and INSPECT TALLYING ... BEFORE INITIAL as a table lookup; integer intermediates (volume / 5, excess * 0.004 / 10 then * 10); DIVIDE ... REMAINDER for round-up; EVALUATE TRUE ALSO with THRU and ANY; ROUNDED vs truncation; JUSTIFIED RIGHT; GO TO out of a PERFORM THRU range. |
| STOCKVAL | 223 | file -> file + stdout | 4 | GO TO driven read loop with AT END; OCCURS table with COMP-3 members and linear search; DIVIDE ... ROUNDED ON SIZE ERROR (zero quantity); negative value moved into an unsigned average (sign lost); rounding residue written off; silent truncation of the grand value; trailing `-` and `+` edits; WRITE FROM group; old-style nested IF without END-IF. |
| TAXWHLD | 224 | file -> file + stdout | 4 | Decimal-to-integer and decimal-to-fraction MOVEs (high- and low-order truncation); a rounding rule that is neither ROUNDED nor truncation; SIGN LEADING SEPARATE in input and output records; negative values in `-`/`+` floating edits; DISPLAY of a signed zoned total; silent truncation (social insurance into 9(7), net pay into S9(8)); DIVIDE/MULTIPLY to cut to thousands; EVALUATE TRUE brackets; NEXT SENTENCE. |
| TIMECARD | 248 | stdin -> stdout | 4 | Two REDEFINES views of the same input area; day-name table via REDEFINES; DIVIDE ... REMAINDER for HHMM split and 15-minute rounding, including GIVING into numeric-edited items; ROUNDED vs truncated averages and pay; INITIALIZE of a group; EVALUATE dispatch; old-style nested IF ... ELSE IF closed by one period; PERFORM THRU with GO TO error exit and fall-through paragraph (3300). |
| UTILBILL | 209 | stdin -> stdout | 4 | 2-D OCCURS table loaded through REDEFINES; COMP-3 with V; signed rate; ROUNDED discount vs truncated tax; silent high-order truncation of the 9(7) run total; `$`/`-`/`Z` edits; 88-levels; PERFORM THRU with fall-through (3000 thru 3900 runs 3200 in line) and GO TO; period-terminated IFs; literal shorter than field in comparison. |

## Notes on observed runtime behaviour

- All programs terminate on empty input, missing input files, binary garbage and over-long
  lines; stdin loops are bounded by a line limit and treat a blank line or end of input
  (ACCEPT then returns spaces) as the end.
- Text is byte-oriented. Shift-JIS (cp932) data appears only in input (LOYALTY, REFORMAT,
  SALESAGG); the sources are pure ASCII. Sample inputs and expected outputs for those programs
  are cp932 bytes, not UTF-8, and may contain half of a double-byte character.
- GnuCOBOL 3.1.2 quirk seen while fuzzing: a 0x03 byte on stdin makes the runtime raise SIGINT
  inside ACCEPT; the program then ends with exit code 2 and a message on stderr. This is
  deterministic but comes from the runtime, not from the programs. No sample contains 0x03.
