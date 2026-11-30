# PAYROLL

Weekly payroll register: overtime (1.5x over 40h, 2x over 60h), tax bracket by gross and dependents, pension, union dues, totals.

**Input.** stdin, one employee per line (max 50; `END` or blank line stops): cols 1-5 id, 6 type `H`/`S`/`P`, 7-10 hours `9(3)V9`, 11-16 rate `9(4)V99`, 17 dependents `0-9` (blank = 0), 18 union `Y`/`N`.

**Pitfalls exercised.** COMP-3 decimals; ROUNDED (pension, gross) vs truncation (tax); ON SIZE ERROR on gross; silent wrap of TOTAL GROSS at 999,999.99; signed net pay with floating `-` edit and raw signed DISPLAY; EVALUATE with THRU and ALSO; 88-levels; REDEFINES of validated text as numeric; decimal intermediate in `ot / hours * 100`; edited pictures `Z , . - $`.

**Exit code.** RC 4 if any line was rejected.
