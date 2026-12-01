# CURRCONV

Currency conversion through a built-in JPY-based rate table, rounding or truncating to the minor unit of the target currency (0, 2 or 3 decimals), with fee and cross rate.

**Input.** stdin, one request per line (max 40; `END` or blank stops): cols 1-5 from currency, 6-10 to currency (3 letters, space padded, lower case accepted), 11-19 amount `9(7)V99`, 20 mode `R`/`T` (blank = R). Currencies: JPY USD EUR GBP KRW BHD CNY.

**Pitfalls exercised.** Table built by REDEFINES over VALUE literals; OCCURS + VARYING lookup; 5-byte vs 3-byte alphanumeric comparison; COMP-3 with 4 and 6 decimals; ROUNDED vs truncation at three scales; EVALUATE ... ALSO; ON SIZE ERROR; decimal intermediate in `x / 10000 * 15`; truncation when adding a V9(4) value to an integer total; `Z , .` edits; INSPECT CONVERTING on a reference-modified group.

**Exit code.** RC 4 if any request failed.
