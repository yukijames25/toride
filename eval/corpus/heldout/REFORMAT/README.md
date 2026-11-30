Customer master conversion from a comma-separated extract to a fixed-layout host file with trailer record.

Input: File `CUSTIN.DAT`, one CSV line (max 80 bytes): id(1-6 digits),name(Shift-JIS, up to 24 bytes),prefecture(2 digits 01-47),postal(NNNNNNN or NNN-NNNN),balance(optional `-`, 1-9 digits),status(A/S/C). Lines starting with `#` are comments. Writes `CUSTOUT.DAT` (46-byte records). RC 12 no input file, 4 rejects.

Pitfalls exercised: Shift-JIS name cut to 12 bytes by MOVE (possibly mid-character); UNSTRING DELIMITED BY with TALLYING; JUSTIFIED RIGHT receiving fields and INSPECT REPLACING LEADING for zero fill; REDEFINES alphanumeric as numeric; STRING to rebuild the postal code; SIGN TRAILING SEPARATE output; WRITE FROM a group; EVALUATE THRU; a PERFORM THRU range that falls through seven paragraphs with GO TO to the reject exit.
