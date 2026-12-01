       IDENTIFICATION DIVISION.
       PROGRAM-ID. STOCKVAL.
      * ---------------------------------------------------------------
      *  INVENTORY VALUATION - MOVING AVERAGE METHOD
      *  TRANS.DAT  : R=RECEIPT  I=ISSUE  T=RETURN TO SUPPLIER
      *               C=PHYSICAL COUNT
      *  STOCK.RPT  : LEDGER LINE PER POSTED TRANSACTION + BALANCES
      * ---------------------------------------------------------------
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT TRANS-FILE ASSIGN TO "TRANS.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS FS-TRANS.
           SELECT REPORT-FILE ASSIGN TO "STOCK.RPT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS FS-REPORT.
       DATA DIVISION.
       FILE SECTION.
       FD  TRANS-FILE.
       01  TRANS-REC.
           05  TR-TYPE             PIC X.
           05  TR-ITEM             PIC X(6).
           05  TR-QTY-X            PIC X(5).
           05  TR-QTY REDEFINES TR-QTY-X PIC 9(5).
           05  TR-COST-X           PIC X(7).
           05  TR-COST REDEFINES TR-COST-X PIC 9(5)V99.
       FD  REPORT-FILE.
       01  REPORT-REC              PIC X(72).
       WORKING-STORAGE SECTION.
       01  FS-TRANS                PIC XX.
       01  FS-REPORT               PIC XX.
       01  WS-SEQ                  PIC 9(4) VALUE 0.
       01  WS-REJECTS              PIC 9(4) VALUE 0.
       01  WS-ITEM-COUNT           PIC 99 VALUE 0.
       01  WS-I                    PIC 99 VALUE 0.
       01  WS-REASON               PIC X(24) VALUE SPACES.
       01  ITEM-TABLE.
           05  ITEM-ENTRY OCCURS 11 TIMES.
               10  IT-CODE         PIC X(6).
               10  IT-QTY          PIC 9(6).
               10  IT-AVG          PIC 9(5)V99 COMP-3.
               10  IT-VALUE        PIC S9(9)V99 COMP-3.
       01  WS-WORK.
           05  WS-MOVE-VALUE       PIC S9(9)V99 COMP-3 VALUE 0.
           05  WS-COUNT-DIFF       PIC S9(6) VALUE 0.
           05  WS-DUST             PIC S9(9)V99 COMP-3 VALUE 0.
           05  WS-GRAND-VALUE      PIC S9(9)V99 COMP-3 VALUE 0.
           05  WS-GRAND-QTY        PIC 9(7) VALUE 0.
       01  LEDGER-LINE.
           05  LL-SEQ              PIC 9(4).
           05  FILLER              PIC X VALUE SPACE.
           05  LL-TYPE             PIC X.
           05  FILLER              PIC X VALUE SPACE.
           05  LL-ITEM             PIC X(6).
           05  LL-QTY              PIC ZZ,ZZ9.
           05  LL-MOVE-VALUE       PIC ZZZ,ZZZ,ZZ9.99-.
           05  LL-ON-HAND          PIC ZZZ,ZZ9.
           05  LL-AVG              PIC ZZ,ZZ9.99.
           05  LL-VALUE            PIC ZZZ,ZZZ,ZZ9.99-.
       01  BALANCE-LINE.
           05  FILLER              PIC X(8) VALUE "BALANCE ".
           05  BL-ITEM             PIC X(6).
           05  BL-QTY              PIC ZZZ,ZZ9.
           05  FILLER              PIC X(3) VALUE " @ ".
           05  BL-AVG              PIC ZZ,ZZ9.99.
           05  FILLER              PIC X(3) VALUE " = ".
           05  BL-VALUE            PIC ZZZ,ZZZ,ZZ9.99-.
       01  WS-DIFF-EDIT            PIC +ZZZ,ZZ9.
       01  WS-DUST-EDIT            PIC +ZZ,ZZ9.99.
       PROCEDURE DIVISION.
       0000-BEGIN.
           OPEN INPUT TRANS-FILE.
           IF FS-TRANS NOT = "00"
               DISPLAY "STOCKVAL: TRANS.DAT NOT AVAILABLE (" FS-TRANS
                   ")"
               MOVE 12 TO RETURN-CODE
               STOP RUN.
           OPEN OUTPUT REPORT-FILE.
           MOVE SPACES TO ITEM-TABLE.
           PERFORM 0500-CLEAR-ENTRY
               VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 11.
       1000-READ-NEXT.
           MOVE SPACES TO TRANS-REC.
           READ TRANS-FILE
               AT END GO TO 8000-END-OF-FILE.
           IF WS-SEQ = 9999
               DISPLAY "STOCKVAL: TRANSACTION LIMIT REACHED"
               GO TO 8000-END-OF-FILE.
           ADD 1 TO WS-SEQ.
           IF TR-QTY-X NOT NUMERIC
               MOVE "QUANTITY NOT NUMERIC" TO WS-REASON
               GO TO 1900-REJECT.
           IF TR-QTY = ZERO AND TR-TYPE NOT = "C"
               MOVE "ZERO QUANTITY" TO WS-REASON
               GO TO 1900-REJECT.
           PERFORM 0600-FIND-ITEM.
           IF TR-TYPE = "R"
               GO TO 2000-RECEIPT.
           IF TR-TYPE = "I"
               GO TO 3000-ISSUE.
           IF TR-TYPE = "T"
               GO TO 4000-RETURN.
           IF TR-TYPE = "C"
               GO TO 5000-COUNT.
           MOVE "UNKNOWN TRANSACTION TYPE" TO WS-REASON.
       1900-REJECT.
           ADD 1 TO WS-REJECTS.
           DISPLAY "REJECT " WS-SEQ " [" TR-TYPE "] " TR-ITEM " "
               WS-REASON.
           GO TO 1000-READ-NEXT.
       2000-RECEIPT.
           IF TR-COST-X NOT NUMERIC
               MOVE "COST NOT NUMERIC" TO WS-REASON
               GO TO 1900-REJECT.
           IF WS-I > WS-ITEM-COUNT
               IF WS-ITEM-COUNT = 10
                   MOVE "ITEM TABLE FULL" TO WS-REASON
                   GO TO 1900-REJECT
               ELSE
                   ADD 1 TO WS-ITEM-COUNT
                   MOVE TR-ITEM TO IT-CODE (WS-I).
           COMPUTE WS-MOVE-VALUE = TR-QTY * TR-COST.
           ADD WS-MOVE-VALUE TO IT-VALUE (WS-I).
           ADD TR-QTY TO IT-QTY (WS-I)
               ON SIZE ERROR
                   SUBTRACT WS-MOVE-VALUE FROM IT-VALUE (WS-I)
                   MOVE "QUANTITY OVERFLOW" TO WS-REASON
                   GO TO 1900-REJECT.
           PERFORM 0700-NEW-AVERAGE.
           GO TO 6000-POST.
       3000-ISSUE.
           IF WS-I > WS-ITEM-COUNT
               MOVE "ITEM NOT ON FILE" TO WS-REASON
               GO TO 1900-REJECT.
           IF TR-QTY > IT-QTY (WS-I)
               MOVE "INSUFFICIENT STOCK" TO WS-REASON
               GO TO 1900-REJECT.
           COMPUTE WS-MOVE-VALUE ROUNDED = TR-QTY * IT-AVG (WS-I).
           SUBTRACT TR-QTY FROM IT-QTY (WS-I).
           SUBTRACT WS-MOVE-VALUE FROM IT-VALUE (WS-I).
           COMPUTE WS-MOVE-VALUE = ZERO - WS-MOVE-VALUE.
           IF IT-QTY (WS-I) = ZERO AND IT-VALUE (WS-I) NOT = ZERO
               MOVE IT-VALUE (WS-I) TO WS-DUST
               MOVE WS-DUST TO WS-DUST-EDIT
               DISPLAY "ITEM " TR-ITEM " ROUNDING WRITTEN OFF "
                   WS-DUST-EDIT
               MOVE ZERO TO IT-VALUE (WS-I).
           GO TO 6000-POST.
       4000-RETURN.
           IF WS-I > WS-ITEM-COUNT
               MOVE "ITEM NOT ON FILE" TO WS-REASON
               GO TO 1900-REJECT.
           IF TR-COST-X NOT NUMERIC
               MOVE "COST NOT NUMERIC" TO WS-REASON
               GO TO 1900-REJECT.
           IF TR-QTY > IT-QTY (WS-I)
               MOVE "INSUFFICIENT STOCK" TO WS-REASON
               GO TO 1900-REJECT.
           COMPUTE WS-MOVE-VALUE = ZERO - (TR-QTY * TR-COST).
           ADD WS-MOVE-VALUE TO IT-VALUE (WS-I).
           SUBTRACT TR-QTY FROM IT-QTY (WS-I).
           PERFORM 0700-NEW-AVERAGE.
           GO TO 6000-POST.
       5000-COUNT.
           IF WS-I > WS-ITEM-COUNT
               MOVE "ITEM NOT ON FILE" TO WS-REASON
               GO TO 1900-REJECT.
           COMPUTE WS-COUNT-DIFF = TR-QTY - IT-QTY (WS-I).
           MOVE WS-COUNT-DIFF TO WS-DIFF-EDIT.
           DISPLAY "ITEM " TR-ITEM " COUNT VARIANCE " WS-DIFF-EDIT.
           COMPUTE WS-MOVE-VALUE = WS-COUNT-DIFF * IT-AVG (WS-I).
           MOVE TR-QTY TO IT-QTY (WS-I).
           COMPUTE IT-VALUE (WS-I) = IT-QTY (WS-I) * IT-AVG (WS-I).
       6000-POST.
           MOVE WS-SEQ TO LL-SEQ.
           MOVE TR-TYPE TO LL-TYPE.
           MOVE TR-ITEM TO LL-ITEM.
           MOVE TR-QTY TO LL-QTY.
           MOVE WS-MOVE-VALUE TO LL-MOVE-VALUE.
           MOVE IT-QTY (WS-I) TO LL-ON-HAND.
           MOVE IT-AVG (WS-I) TO LL-AVG.
           MOVE IT-VALUE (WS-I) TO LL-VALUE.
           WRITE REPORT-REC FROM LEDGER-LINE.
           GO TO 1000-READ-NEXT.
       8000-END-OF-FILE.
           PERFORM 8100-BALANCE
               VARYING WS-I FROM 1 BY 1 UNTIL WS-I > WS-ITEM-COUNT.
           MOVE "TOTAL " TO BL-ITEM.
           MOVE WS-GRAND-QTY TO BL-QTY.
           MOVE ZERO TO BL-AVG.
           MOVE WS-GRAND-VALUE TO BL-VALUE.
           WRITE REPORT-REC FROM BALANCE-LINE.
           CLOSE TRANS-FILE REPORT-FILE.
           DISPLAY "TRANSACTIONS " WS-SEQ " REJECTED " WS-REJECTS
               " ITEMS " WS-ITEM-COUNT.
           DISPLAY "STOCK VALUE" BL-VALUE.
           IF WS-REJECTS > ZERO
               MOVE 4 TO RETURN-CODE.
           STOP RUN.
       8100-BALANCE.
           MOVE IT-CODE (WS-I) TO BL-ITEM.
           MOVE IT-QTY (WS-I) TO BL-QTY.
           MOVE IT-AVG (WS-I) TO BL-AVG.
           MOVE IT-VALUE (WS-I) TO BL-VALUE.
           WRITE REPORT-REC FROM BALANCE-LINE.
           ADD IT-QTY (WS-I) TO WS-GRAND-QTY.
           ADD IT-VALUE (WS-I) TO WS-GRAND-VALUE.
       0500-CLEAR-ENTRY.
           MOVE ZERO TO IT-QTY (WS-I) IT-AVG (WS-I) IT-VALUE (WS-I).
       0600-FIND-ITEM.
           PERFORM 0610-STEP
               VARYING WS-I FROM 1 BY 1
               UNTIL WS-I > WS-ITEM-COUNT
                  OR IT-CODE (WS-I) = TR-ITEM.
       0610-STEP.
           EXIT.
       0700-NEW-AVERAGE.
           DIVIDE IT-VALUE (WS-I) BY IT-QTY (WS-I)
               GIVING IT-AVG (WS-I) ROUNDED
               ON SIZE ERROR
                   MOVE ZERO TO IT-AVG (WS-I)
                   MOVE ZERO TO IT-VALUE (WS-I).
