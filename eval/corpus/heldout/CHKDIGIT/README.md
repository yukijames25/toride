Check-digit verification of account numbers: Luhn (mod 10), ISBN-style mod 11 with X, and a weighted mod-10 seven-digit bank number.

Input: stdin, one number per line: scheme(5: `LUHN`, `MOD11`, `BANK7`, any case) blank(1) number(24, hyphens ignored). Ends at `QUIT`, blank line, EOF or 200 lines. RC 8 format errors, 4 wrong check digits.

Pitfalls exercised: UNSTRING ... DELIMITED BY ALL SPACE TALLYING; INSPECT TALLYING/REPLACING; STRING of a numeric item; reference modification with computed start/length; single-character alphanumeric-to-numeric MOVEs and back; DIVIDE ... REMAINDER and FUNCTION MOD; weight table via REDEFINES; 88-level compared against a longer field; EVALUATE with stacked WHEN; sections with GO TO exit.
