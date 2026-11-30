Life insurance premium rating: base rate by age band and smoker status, plan/sex/size/payment-mode factors, riders, referral and decline rules.

Input: stdin, one application per line: policy(8) age(3) sex(1: M/F) smoker(1: Y/N) plan(2: T1/T2/W1/E1) sum-assured(9) mode(1: A/S/M) riders(1, digit or blank). Ends at `*END`, blank line, EOF or 150 lines. RC 8 invalid input, 4 referred.

Pitfalls exercised: EVALUATE with ALSO and THRU; COMP-3 rates with three decimals; integer intermediate (cover / 1000 into an integer field); ROUNDED; ON SIZE ERROR used as a business rule; decimal-to-integer MOVE truncation of the instalment; signed adjustment with `+` edit; `$` floating and `*` check-protect edits; 88-levels with SET.
