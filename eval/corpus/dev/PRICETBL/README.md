# PRICETBL

Order pricing: quantity-tier price lookup in a two-dimensional table, class/quantity discount, coupon validation, small-order charge.

**Input.** stdin, one order line per line (max 40; `END` or blank stops): col 1 class `R`/`W`/`V`, 2-5 item (`A100 B200 C300 D400 E500`), 6-9 qty `9(4)`, 10-15 coupon `CPnnXX` (nn = 01-30 %, XX = first two bytes of the item or `**`).

**Pitfalls exercised.** Two-dimensional OCCURS over REDEFINES; descending VARYING; EVALUATE value ALSO range (THRU); PERFORM THRU with several GO TO and fall-through paragraphs; reference modification; alphanumeric-to-numeric MOVE; ROUNDED discount vs truncated unit price (4 decimals); ON SIZE ERROR on MULTIPLY; `$` floating and `*` check-protect edits.

**Exit code.** RC 4 if any line was rejected.
