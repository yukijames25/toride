# ADDRFMT

Mailing-label formatter for comma-separated customer records holding Shift-JIS text; writes four label lines per accepted customer.

**Input.** `CUST.DAT`, one record per line (first 100 bytes used): `ID(5),NAME(20),ZIP(8),PREFECTURE(8),ADDRESS(30),TEL(13),CLASS(4)`; widths are bytes, longer fields are cut. ZIP is `1234567` or `123-4567`; class `VIP`, `CO` or other. stdin unused. Writes `LABELS.OUT`.

**Pitfalls exercised.** UNSTRING (TALLYING, POINTER), STRING (DELIMITED BY SPACE / two spaces / SIZE, POINTER, ON OVERFLOW), INSPECT (REPLACING, CONVERTING, TALLYING); JUSTIFIED RIGHT receiving field; reference modification; SJIS truncation by MOVE (20 to 14 bytes) and by STRING overflow (32-byte line), both able to split a character; alphanumeric comparison of different lengths; PERFORM THRU with GO TO and fall-through; line-sequential output strips trailing spaces.

**Exit code.** RC 8 missing CUST.DAT, 4 if any record was rejected.
