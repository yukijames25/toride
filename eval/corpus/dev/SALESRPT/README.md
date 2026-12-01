# SALESRPT

Fixed-column sales report with region control breaks, commission tiers, region subtotals and control totals.

**Input.** `SALES.DAT` (expected in region order): cols 1-2 region, 3-8 rep, 9 sign (`+`,`-`,blank), 10-17 amount `9(6)V99` (leading spaces allowed), 18 type `S`ale/`R`eturn. stdin unused. Writes `REPORT.OUT`.

**Pitfalls exercised.** `SIGN LEADING SEPARATE` input via REDEFINES; edited pictures `Z , . - + $ * CR DB`; silent wrap of the region subtotal (`S9(6)V99`) vs ON SIZE ERROR on the grand total; ROUNDED commission; alphanumeric `<` for sequence check; PERFORM THRU, GO TO, fall-through; STRING; INSPECT on a reference-modified field; group records with VALUE and WRITE FROM; AT END read loop.

**Exit code.** RC 8 missing SALES.DAT, 12 grand total overflow, 4 rejects or sequence errors.
