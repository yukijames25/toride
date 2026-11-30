Monthly sales commission: marginal brackets, tenure multiplier, quota bonus, cap, and clawback on negative sales.

Input: File `SALESREP.DAT`, one record per rep: id(5) name(12) sales(9 digits, 2 implied decimals)+sign(1: + or -) quota(7) tenure-years(2). Writes `COMMPAY.DAT` and a register on stdout. RC 12 no input file, 8 total overflow, 4 skipped records.

Pitfalls exercised: SIGN TRAILING/LEADING SEPARATE in file records; REDEFINES of record areas; bracket table via REDEFINES + OCCURS; COMP-3; ROUNDED vs truncation (clawback); division by zero caught by ON SIZE ERROR; guarded ADD vs unguarded ADD that silently wraps; `CR`/`DB` edits; EVALUATE THRU; sections; LINE SEQUENTIAL read/write.
