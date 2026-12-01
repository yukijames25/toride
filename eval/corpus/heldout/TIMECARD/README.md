Weekly time cards: quarter-hour rounding, statutory break, overnight shifts, daily and weekly overtime, holiday pay.

Input: stdin. `E` line: `E` employee(5) hourly-rate(4). `D` line: `D` day(3: MON..SUN) clock-in(4 HHMM) clock-out(4 HHMM) break-minutes(3, blank = 0) holiday-flag(1: H or blank). Ends at `END`, blank line, EOF or 150 lines. RC 4 if any card was in error.

Pitfalls exercised: Two REDEFINES views of the same input area; day-name table via REDEFINES; DIVIDE ... REMAINDER for HHMM split and 15-minute rounding, including GIVING into numeric-edited items; ROUNDED vs truncated averages and pay; INITIALIZE of a group; EVALUATE dispatch; old-style nested IF ... ELSE IF closed by one period; PERFORM THRU with GO TO error exit and fall-through paragraph (3300).
