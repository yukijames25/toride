Loyalty point ledger: points earned by rank, customer-day bonus, expiry by age in months, redemption, per-member summary.

Input: stdin. Line 1: processing date YYYYMMDD. Then one transaction per line: member(6) name(16 bytes, Shift-JIS) date(8) type(1: P purchase/B bonus/R redeem) amount(7) rank(1: G/S/B/blank). Ends at `EOF`, blank line, end of input or 100 lines. RC 16 bad processing date, 4 transaction errors.

Pitfalls exercised: Shift-JIS names in PIC X(16): reference modification (1:10) and a 20-byte STRING label can cut a double-byte character in half; byte length != character count; date table via REDEFINES; leap year by DIVIDE ... REMAINDER; EVALUATE THRU on a signed item; truncation in COMPUTE (base * 1.5); DISPLAY of signed and unsigned zoned items; group/alphanumeric comparisons of different lengths; PERFORM THRU with GO TO exits.
