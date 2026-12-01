# GRADES

Exam statistics: stores up to 20 scores, bubble-sorts descending, prints a ranking with ties, letter grades and a bar chart, then average / median / pass rate.

**Input.** stdin, one student per line (max 30 read, 20 stored; `END` or blank stops): cols 1-10 name (bytes, SJIS allowed), 11-13 score `000-100` (leading spaces allowed) or `ABS`.

**Pitfalls exercised.** OCCURS table, nested VARYING, group swap; EVALUATE with THRU; DIVIDE ... REMAINDER; ROUNDED vs truncated average; decimal intermediate in `pass / count * 100`; JUSTIFIED RIGHT move that drops left bytes (can split an SJIS character); numeric-to-alphanumeric MOVE (left aligned, padded); reference modification with variable length; INSPECT REPLACING LEADING; 88 on table element.

**Exit code.** RC 8 no valid score, 4 if any input error.
