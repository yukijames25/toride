# INVUPD

Inventory master update: loads `MASTER.DAT` into a 20-entry table, applies `TRANS.DAT` (receipt, issue, signed adjustment, new item, delete), writes `NEWMAST.DAT`, logs every transaction and a reorder list.

**Input.** `MASTER.DAT`: cols 1-6 item, 7-18 description, 19-23 qty `9(5)`, 24-27 reorder point `9(4)`. `TRANS.DAT`: col 1 type, 2-7 item; for `R`/`I`/`A` col 8 sign (`+`,`-`,blank) and 9-13 qty; for `N` cols 8-19 description, 20-24 qty, 25-28 reorder; `D` nothing more. stdin unused.

**Pitfalls exercised.** REDEFINES (two layouts of one record area); group MOVE of a table entry to a shorter record; OCCURS with VARYING search; EVALUATE ... ALSO with THRU; signed work fields and `+` edit, raw signed DISPLAY; 6-byte vs 4-byte alphanumeric comparison (space padding); silent wrap of the 5-digit UNITS MOVED counter; alphanumeric-to-numeric MOVE; 88 on a table element; two input files, one output file.

**Exit code.** RC 8 missing MASTER.DAT, 4 if any transaction was rejected. Missing TRANS.DAT is not an error.
