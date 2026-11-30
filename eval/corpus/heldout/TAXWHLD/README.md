Monthly payroll: social insurance with the '50 sen' rounding rule, dependents deduction, bracketed income tax with surtax, signed year-end adjustment, net pay.

Input: File `PAYROLL.DAT`: employee(6) name(14) gross(8) dependents(2) adjustment-sign(1: +/-/blank) adjustment(7) status(1: R regular/P part-time/X exempt). Writes `PAYSLIP.DAT` and a register on stdout. RC 16 no input file, 8 invalid records, 4 negative net pay.

Pitfalls exercised: Decimal-to-integer and decimal-to-fraction MOVEs (high- and low-order truncation); a rounding rule that is neither ROUNDED nor truncation; SIGN LEADING SEPARATE in input and output records; negative values in `-`/`+` floating edits; DISPLAY of a signed zoned total; silent truncation (social insurance into 9(7), net pay into S9(8)); DIVIDE/MULTIPLY to cut to thousands; EVALUATE TRUE brackets; NEXT SENTENCE.
