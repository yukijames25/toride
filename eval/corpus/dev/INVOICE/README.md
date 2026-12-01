# INVOICE

Invoice with Japanese consumption tax (10% / reduced 8% / exempt): tax computed per line and per class total, three rounding methods, printed invoice file.

**Input.** stdin line 1: col 1 basis `L`/`T` (blank = L), col 2 method `D`own/`R`ound/`U`p (blank = D). `ITEMS.DAT` records: cols 1-6 code, 7-22 name (16 bytes, Shift-JIS allowed), 23-25 qty `9(3)`, 26-31 unit price `9(6)`, 32 tax class `S`/`R`/`E`. Writes `INVOICE.OUT`.

**Pitfalls exercised.** ROUNDED vs truncation vs round-up via DIVIDE ... REMAINDER; per-line vs per-total rounding difference (signed, `-` edit); COMP-3; ON SIZE ERROR / NOT ON SIZE ERROR; SJIS name cut from 16 to 12 bytes (can split a double-byte character); OCCURS table; `*` check-protect and `Z ,` edits; group record WRITE FROM; file read loop with AT END, FILE STATUS.

**Exit code.** RC 8 bad options or missing ITEMS.DAT, 12 subtotal overflow, 4 rejected lines.
