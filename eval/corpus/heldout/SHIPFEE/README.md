Parcel freight quotation: zone x weight-band tariff, volumetric weight, express/cool surcharges, insurance, fuel levy and tax.

Input: stdin, one order per line: order(6) zone(1: A-E, lower case accepted) weight-grams(6) length(3) width(3) height(3) cm, service(1: S/E/C) insured-value(7, optional). Ends at `//`, blank line, EOF or 120 lines. RC 4 if any order was refused.

Pitfalls exercised: 2-D OCCURS tariff through REDEFINES; OCCURS inside a REDEFINES of the input line; INSPECT CONVERTING and INSPECT TALLYING ... BEFORE INITIAL as a table lookup; integer intermediates (volume / 5, excess * 0.004 / 10 then * 10); DIVIDE ... REMAINDER for round-up; EVALUATE TRUE ALSO with THRU and ANY; ROUNDED vs truncation; JUSTIFIED RIGHT; GO TO out of a PERFORM THRU range.
