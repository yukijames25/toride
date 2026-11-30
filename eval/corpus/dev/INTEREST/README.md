# INTEREST

Simple and compound interest; shows rounded-per-period vs truncated-per-period balances, a 7-digit "legacy" field and the rule of 72.

**Input.** stdin, one request per line (max 20; `END` or blank stops): col 1 kind `S`/`C`, 2-10 principal `9(7)V99`, 11-15 annual rate % `9(2)V9(3)`, 16-17 years `01-50`, 18 compounding `A`/`S`/`Q`/`M` (blank = A).

**Pitfalls exercised.** COMP-3 with V; ROUNDED vs truncation accumulated over up to 600 periods; stored period rate truncated to 6 decimals vs full-precision expression; ON SIZE ERROR (balance overflow, 72/rate); silent high-order truncation (MOVE into `9(5)V99`); `+` floating edit; 88-levels; VARYING loop.

**Exit code.** RC 4 if any request failed.
