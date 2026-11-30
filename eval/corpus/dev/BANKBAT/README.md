# BANKBAT

Bank account batch: deposits, withdrawals with overdraft limit and NSF fee, flat fees, credit/debit interest.

**Input.** stdin line 1 header: cols 1-8 account, 9 sign `+`/`-`, 10-18 opening balance `9(7)V99`, 19-23 overdraft limit `9(5)`. Then up to 100 lines (`END` or blank stops): col 1 code `D`/`W`/`F`/`I`, cols 2-10 amount `9(7)V99` (for `I`: rate in %, max 20.00).

**Pitfalls exercised.** `S9(7)V99 SIGN LEADING SEPARATE` balance displayed raw; `CR`, `DB`, `$`, `+` edits; PERFORM THRU with GO TO and paragraph fall-through; ROUNDED credit interest vs truncation toward zero of negative debit interest; ON SIZE ERROR (reject or waive); silent wrap of DEPOSITS total; 88-levels.

**Exit code.** RC 8 invalid header, 4 any reject (incl. NSF), 1 closing balance negative.
