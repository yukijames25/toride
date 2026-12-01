# DATECHK

Validates YYYYMMDD dates (1900-2099, leap years), prints weekday, day serial and a holiday/weekend note, and the signed day count between two dates.

**Input.** stdin, one line per pair (max 30; `END` or blank stops): cols 1-8 first date, 9-16 optional second date.

**Pitfalls exercised.** REDEFINES of a text date as numeric parts and of literals as OCCURS tables; DIVIDE ... REMAINDER (leap test, weeks/days); integer quotients via separate DIVIDE statements where one COMPUTE would keep fractions; signed difference shown raw and with `+` edit; signed-to-unsigned MOVE (absolute value); EVALUATE TRUE ALSO TRUE and value ALSO THRU; 88 with THRU; FUNCTION MOD.

**Exit code.** RC 4 if any date was invalid.
