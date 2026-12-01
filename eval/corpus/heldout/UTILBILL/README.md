Electric utility billing with a three-step tariff per customer class (R/C/I), fuel adjustment, senior discount, tax and minimum bill.

Input: stdin, one meter reading per line: cust-id(6) class(1: R/C/I) prev-reading(6) curr-reading(6) discount-flag(1: S or blank). Ends at `END`, a blank line, EOF or 200 lines. RC 4 if any line was in error.

Pitfalls exercised: 2-D OCCURS table loaded through REDEFINES; COMP-3 with V; signed rate; ROUNDED discount vs truncated tax; silent high-order truncation of the 9(7) run total; `$`/`-`/`Z` edits; 88-levels; PERFORM THRU with fall-through (3000 thru 3900 runs 3200 in line) and GO TO; period-terminated IFs; literal shorter than field in comparison.
