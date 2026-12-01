Sales summary with branch (minor) and region (major) control breaks, grand total and per-branch share of total.

Input: File `SALESTX.DAT`, sorted by region+branch: region(2) branch(4) branch-name(10 bytes, Shift-JIS) product(5) quantity(4) sign(1: +/-/blank) amount(8). Writes `SUMMARY.DAT` (one record per branch) and a report on stdout. RC 12 no input file, 2 no valid data, 4 skipped lines.

Pitfalls exercised: Control breaks with PERFORM THRU where a region change falls through the branch break into the region break; GO TO; group key comparison; `MISC`/`SVC` literals compared with a 5-byte field; signed zoned field written to a file (overpunched sign byte); trailing `-`, `CR` and `*` edits; DIVIDE ... ROUNDED ON SIZE ERROR; silent truncation of S9(9) totals; Shift-JIS branch name cut by (1:6); abbreviated combined conditions.
