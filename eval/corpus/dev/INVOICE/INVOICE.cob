       IDENTIFICATION DIVISION.
       PROGRAM-ID. INVOICE.
      *****************************************************************
      * INVOICE WITH JAPANESE CONSUMPTION TAX (10% / REDUCED 8%).
      * COMPARES TAX ROUNDED PER LINE WITH TAX ROUNDED PER TOTAL.
      * STDIN LINE 1: COL 1 BASIS  L=PER LINE T=PER TOTAL (BLANK=L)
      *               COL 2 METHOD D=DOWN R=ROUND U=UP    (BLANK=D)
      * ITEMS.DAT:    COL 1-6 CODE, 7-22 NAME (SJIS), 23-25 QTY,
      *               26-31 UNIT PRICE (YEN), 32 TAX CLASS S/R/E
      * INVOICE.OUT:  PRINTED INVOICE (NAME COLUMN IS 12 BYTES)
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ITEM-FILE ASSIGN TO "ITEMS.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-ITEM-STATUS.
           SELECT INV-FILE ASSIGN TO "INVOICE.OUT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-INV-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  ITEM-FILE.
       01  ITEM-REC.
           05  IT-CODE          PIC X(6).
           05  IT-NAME          PIC X(16).
           05  IT-QTY-X         PIC X(3).
           05  IT-QTY REDEFINES IT-QTY-X PIC 9(3).
           05  IT-PRICE-X       PIC X(6).
           05  IT-PRICE REDEFINES IT-PRICE-X PIC 9(6).
           05  IT-CLASS         PIC X.
       FD  INV-FILE.
       01  INV-REC              PIC X(60).
       WORKING-STORAGE SECTION.
       01  WS-ITEM-STATUS       PIC XX.
       01  WS-INV-STATUS        PIC XX.
       01  WS-OPTIONS           PIC X(10).
       01  WS-OPT-R REDEFINES WS-OPTIONS.
           05  OPT-BASIS        PIC X.
               88  BASIS-LINE       VALUE "L".
               88  BASIS-TOTAL      VALUE "T".
           05  OPT-METHOD       PIC X.
               88  METHOD-DOWN      VALUE "D".
               88  METHOD-ROUND     VALUE "R".
               88  METHOD-UP        VALUE "U".
           05  FILLER           PIC X(8).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  ITEM-EOF             VALUE "Y".
       01  WS-OVF-SW            PIC X VALUE "N".
           88  TOTAL-OVERFLOW       VALUE "Y".
       01  WS-CLASS-TABLE.
           05  WS-CLASS-ENTRY OCCURS 3 TIMES.
               10  CL-RATE      PIC 99.
               10  CL-BASE      PIC 9(9)  COMP-3.
               10  CL-LINE-TAX  PIC 9(9)  COMP-3.
               10  CL-TOT-TAX   PIC 9(9)  COMP-3.
       01  WS-C                 PIC 9.
       01  WS-LINE-NO           PIC 9(4) VALUE 0.
       01  WS-REJECTS           PIC 9(4) VALUE 0.
       01  WS-AMOUNT            PIC 9(9)  COMP-3.
       01  WS-BASE              PIC 9(9)  COMP-3.
       01  WS-RATE              PIC 99.
       01  WS-PROD              PIC 9(11) COMP-3.
       01  WS-REM               PIC 9(3).
       01  WS-TAX               PIC 9(9)  COMP-3.
       01  WS-SUBTOTAL          PIC 9(9)  COMP-3 VALUE 0.
       01  WS-SUM-LINE-TAX      PIC 9(9)  COMP-3 VALUE 0.
       01  WS-SUM-TOT-TAX       PIC 9(9)  COMP-3 VALUE 0.
       01  WS-TAX-DUE           PIC 9(9)  COMP-3.
       01  WS-TAX-DIFF          PIC S9(9) COMP-3.
       01  WS-GRAND             PIC 9(10) COMP-3.
       01  OUT-DETAIL.
           05  OD-CODE          PIC X(6).
           05  FILLER           PIC X.
           05  OD-NAME          PIC X(12).
           05  FILLER           PIC X.
           05  OD-QTY           PIC ZZ9.
           05  FILLER           PIC X.
           05  OD-AMOUNT        PIC ZZZ,ZZZ,ZZ9.
           05  FILLER           PIC X.
           05  OD-TAX           PIC ZZ,ZZZ,ZZ9.
           05  FILLER           PIC X.
           05  OD-CLASS         PIC X.
       01  OUT-TOTAL.
           05  OT-LABEL         PIC X(22).
           05  OT-AMOUNT        PIC **,***,***,**9.
       01  ED-BASE              PIC ZZZ,ZZZ,ZZ9.
       01  ED-TAX1              PIC ZZZ,ZZZ,ZZ9.
       01  ED-TAX2              PIC ZZZ,ZZZ,ZZ9.
       01  ED-DIFF              PIC ----,--9.
       PROCEDURE DIVISION.
       0000-MAIN.
           MOVE SPACES TO WS-OPTIONS
           ACCEPT WS-OPTIONS
           IF OPT-BASIS = SPACE
               MOVE "L" TO OPT-BASIS
           END-IF
           IF OPT-METHOD = SPACE
               MOVE "D" TO OPT-METHOD
           END-IF
           IF NOT (BASIS-LINE OR BASIS-TOTAL)
              OR NOT (METHOD-DOWN OR METHOD-ROUND OR METHOD-UP)
               DISPLAY "INVALID OPTIONS [" WS-OPTIONS "]"
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           OPEN INPUT ITEM-FILE
           IF WS-ITEM-STATUS NOT = "00"
               DISPLAY "CANNOT OPEN ITEMS.DAT STATUS " WS-ITEM-STATUS
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           OPEN OUTPUT INV-FILE
           INITIALIZE WS-CLASS-TABLE
           MOVE 10 TO CL-RATE (1)
           MOVE 8 TO CL-RATE (2)
           MOVE 0 TO CL-RATE (3)
           PERFORM 1000-READ-ITEM
           PERFORM UNTIL ITEM-EOF
               ADD 1 TO WS-LINE-NO
               PERFORM 2000-PROCESS-ITEM
               PERFORM 1000-READ-ITEM
           END-PERFORM
           PERFORM 5000-TOTALS
           CLOSE ITEM-FILE INV-FILE
           IF TOTAL-OVERFLOW
               MOVE 12 TO RETURN-CODE
           ELSE
               IF WS-REJECTS > 0
                   MOVE 4 TO RETURN-CODE
               END-IF
           END-IF
           STOP RUN.
       1000-READ-ITEM.
           READ ITEM-FILE
               AT END SET ITEM-EOF TO TRUE
           END-READ.
       2000-PROCESS-ITEM.
           EVALUATE IT-CLASS
               WHEN "S"   MOVE 1 TO WS-C
               WHEN "R"   MOVE 2 TO WS-C
               WHEN "E"   MOVE 3 TO WS-C
               WHEN OTHER MOVE 0 TO WS-C
           END-EVALUATE
           IF IT-QTY-X IS NOT NUMERIC OR IT-PRICE-X IS NOT NUMERIC
               DISPLAY "LINE " WS-LINE-NO " REJECTED: NOT NUMERIC"
               ADD 1 TO WS-REJECTS
           ELSE
               IF WS-C = 0
                   DISPLAY "LINE " WS-LINE-NO " REJECTED: TAX CLASS ["
                           IT-CLASS "]"
                   ADD 1 TO WS-REJECTS
               ELSE
                   IF IT-QTY = 0
                       DISPLAY "LINE " WS-LINE-NO " SKIPPED: ZERO QTY"
                   ELSE
                       PERFORM 3000-ADD-ITEM
                   END-IF
               END-IF
           END-IF.
       3000-ADD-ITEM.
           MULTIPLY IT-QTY BY IT-PRICE GIVING WS-AMOUNT
           MOVE WS-AMOUNT TO WS-BASE
           MOVE CL-RATE (WS-C) TO WS-RATE
           PERFORM 4000-CALC-TAX
           ADD WS-AMOUNT TO WS-SUBTOTAL
               ON SIZE ERROR
                   DISPLAY "LINE " WS-LINE-NO " SUBTOTAL OVERFLOW"
                   SET TOTAL-OVERFLOW TO TRUE
               NOT ON SIZE ERROR
                   ADD WS-AMOUNT TO CL-BASE (WS-C) END-ADD
                   ADD WS-TAX TO CL-LINE-TAX (WS-C) END-ADD
           END-ADD
           MOVE SPACES TO OUT-DETAIL
           MOVE IT-CODE TO OD-CODE
      *    16-BYTE NAME INTO A 12-BYTE COLUMN: BYTES ARE CUT, EVEN IN
      *    THE MIDDLE OF A DOUBLE-BYTE CHARACTER.
           MOVE IT-NAME TO OD-NAME
           MOVE IT-QTY TO OD-QTY
           MOVE WS-AMOUNT TO OD-AMOUNT
           MOVE WS-TAX TO OD-TAX
           MOVE IT-CLASS TO OD-CLASS
           WRITE INV-REC FROM OUT-DETAIL.
       4000-CALC-TAX.
           EVALUATE TRUE
               WHEN METHOD-ROUND
                   COMPUTE WS-TAX ROUNDED = WS-BASE * WS-RATE / 100
               WHEN METHOD-DOWN
                   COMPUTE WS-TAX = WS-BASE * WS-RATE / 100
               WHEN METHOD-UP
                   MULTIPLY WS-BASE BY WS-RATE GIVING WS-PROD
                   DIVIDE WS-PROD BY 100 GIVING WS-TAX
                       REMAINDER WS-REM
                   IF WS-REM > 0
                       ADD 1 TO WS-TAX
                   END-IF
           END-EVALUATE.
       5000-TOTALS.
           DISPLAY "INVOICE BASIS " OPT-BASIS " METHOD " OPT-METHOD
                   " LINES " WS-LINE-NO " REJECTED " WS-REJECTS
           PERFORM VARYING WS-C FROM 1 BY 1 UNTIL WS-C > 3
               MOVE CL-BASE (WS-C) TO WS-BASE
               MOVE CL-RATE (WS-C) TO WS-RATE
               PERFORM 4000-CALC-TAX
               MOVE WS-TAX TO CL-TOT-TAX (WS-C)
               ADD WS-TAX TO WS-SUM-TOT-TAX
               ADD CL-LINE-TAX (WS-C) TO WS-SUM-LINE-TAX
               MOVE CL-BASE (WS-C) TO ED-BASE
               MOVE CL-LINE-TAX (WS-C) TO ED-TAX1
               MOVE CL-TOT-TAX (WS-C) TO ED-TAX2
               DISPLAY "RATE " CL-RATE (WS-C) "% BASE " ED-BASE
                       " TAX BY LINE " ED-TAX1 " BY TOTAL " ED-TAX2
           END-PERFORM
           COMPUTE WS-TAX-DIFF = WS-SUM-LINE-TAX - WS-SUM-TOT-TAX
           MOVE WS-TAX-DIFF TO ED-DIFF
           DISPLAY "LINE BASIS MINUS TOTAL BASIS: " ED-DIFF
           IF BASIS-LINE
               MOVE WS-SUM-LINE-TAX TO WS-TAX-DUE
           ELSE
               MOVE WS-SUM-TOT-TAX TO WS-TAX-DUE
           END-IF
           ADD WS-SUBTOTAL WS-TAX-DUE GIVING WS-GRAND
           MOVE "SUBTOTAL" TO OT-LABEL
           MOVE WS-SUBTOTAL TO OT-AMOUNT
           WRITE INV-REC FROM OUT-TOTAL
           MOVE "CONSUMPTION TAX" TO OT-LABEL
           MOVE WS-TAX-DUE TO OT-AMOUNT
           WRITE INV-REC FROM OUT-TOTAL
           MOVE "TOTAL DUE (YEN)" TO OT-LABEL
           MOVE WS-GRAND TO OT-AMOUNT
           WRITE INV-REC FROM OUT-TOTAL
           DISPLAY "TOTAL DUE " OT-AMOUNT.
