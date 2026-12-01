# LOANAMT

Loan amortization schedules (max 3 loans per run), level-payment or equal-principal, with last-instalment adjustment and totals.

**Input.** stdin, one loan per line (`END` or blank stops): cols 1-9 principal `9(7)V99`, 10-13 annual rate % `9(2)V99`, 14-16 months `001-036`, 17 method `L`/`P`.

**Pitfalls exercised.** COMP-3 with up to 9 decimals; ROUNDED everywhere vs a truncated stored monthly rate (difference printed with `+` edit); DIVIDE ... REMAINDER with decimals; ON SIZE ERROR on payment; `PERFORM n TIMES` power loop; out-of-line PERFORM VARYING; signed principal part with trailing `-` edit; DISPLAY of `V9(6)` and COMP-3 items.

**Exit code.** RC 8 no input, 4 if any loan failed.
