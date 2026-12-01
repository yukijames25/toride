Inventory valuation by the moving-average method: receipts, issues, supplier returns and physical counts posted to an item table.

Input: File `TRANS.DAT`: type(1: R/I/T/C) item(6) quantity(5) unit-cost(7, 9(5)V99; needed for R and T). Writes ledger and balances to `STOCK.RPT`, rejects and totals to stdout. RC 12 no input file, 4 rejects.

Pitfalls exercised: GO TO driven read loop with AT END; OCCURS table with COMP-3 members and linear search; DIVIDE ... ROUNDED ON SIZE ERROR (zero quantity); negative value moved into an unsigned average (sign lost); rounding residue written off; silent truncation of the grand value; trailing `-` and `+` edits; WRITE FROM group; old-style nested IF without END-IF.
