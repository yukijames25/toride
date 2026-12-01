Defined-contribution pension projection: yearly roll-forward with stepped-up contributions, then conversion to a level monthly annuity.

Input: stdin, one scenario per line: id(4) age(2) retire-age(2) balance(9) monthly-contribution(6) annual-rate(4, 99V99 percent) payout-years(2). Ends at id `9999`, blank line, EOF or 60 lines. RC 16 fund overflow, 4 rejected scenario.

Pitfalls exercised: COMP-3 with V99 and V9(8); a ROUNDED ledger next to a truncated one with the difference printed; ADD ... ON SIZE ERROR next to an unguarded ADD; integer truncation in COMPUTE (contribution * 1.025); DIVIDE ... REMAINDER; PERFORM n TIMES / VARYING with EXIT PERFORM; divide by zero via SIZE ERROR when the rate is 0; DISPLAY of an unedited COMP-3 item.
