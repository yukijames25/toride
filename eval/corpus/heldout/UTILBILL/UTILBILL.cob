       IDENTIFICATION DIVISION.
       PROGRAM-ID. UTILBILL.
      *****************************************************************
      * ELECTRIC UTILITY BILLING.                                     *
      * READS ONE METER READING PER LINE FROM SYSIN AND PRICES THE    *
      * USAGE THROUGH A THREE-STEP TARIFF PER CUSTOMER CLASS.         *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-INPUT-LINE.
           05  IN-CUST-ID          PIC X(6).
           05  IN-CLASS            PIC X.
               88  CLASS-RESID         VALUE "R".
               88  CLASS-COMM          VALUE "C".
               88  CLASS-INDUS         VALUE "I".
               88  CLASS-VALID         VALUE "R" "C" "I".
           05  IN-PREV-X           PIC X(6).
           05  IN-PREV-9 REDEFINES IN-PREV-X PIC 9(6).
           05  IN-CURR-X           PIC X(6).
           05  IN-CURR-9 REDEFINES IN-CURR-X PIC 9(6).
           05  IN-DISC-FLAG        PIC X.
               88  SENIOR-DISCOUNT     VALUE "S".
               88  DISC-FLAG-VALID     VALUE "S" " ".
           05  FILLER              PIC X(20).
      *    TARIFF TABLE: UPPER LIMIT (KWH) AND RATE PER KWH
       01  RATE-TABLE-VALUES.
           05  FILLER PIC X(30) VALUE "000120198800030026489999993057".
           05  FILLER PIC X(30) VALUE "001000175499999916989999991698".
           05  FILLER PIC X(30) VALUE "010000151205000014339999991321".
       01  RATE-TABLE REDEFINES RATE-TABLE-VALUES.
           05  RT-CLASS OCCURS 3 TIMES.
               10  RT-TIER OCCURS 3 TIMES.
                   15  RT-LIMIT    PIC 9(6).
                   15  RT-RATE     PIC 99V99.
       01  WS-SWITCHES.
           05  WS-END-SW           PIC X VALUE "N".
               88  END-OF-INPUT        VALUE "Y".
           05  WS-MIN-SW           PIC X VALUE "N".
               88  MINIMUM-APPLIED     VALUE "Y".
       01  WS-COUNTERS.
           05  WS-LINE-CNT         PIC 9(4) COMP VALUE 0.
           05  WS-BILL-CNT         PIC 9(4) COMP VALUE 0.
           05  WS-ERR-CNT          PIC 9(4) COMP VALUE 0.
           05  WS-C                PIC 9 VALUE 0.
           05  WS-T                PIC 9 VALUE 0.
       01  WS-WORK.
           05  WS-USAGE            PIC 9(7) VALUE 0.
           05  WS-REMAIN           PIC 9(7) VALUE 0.
           05  WS-PREV-LIMIT       PIC 9(6) VALUE 0.
           05  WS-TIER-WIDTH       PIC 9(6) VALUE 0.
           05  WS-TIER-QTY         PIC 9(6) VALUE 0.
           05  WS-TIER-AMT         PIC 9(8)V99 COMP-3 VALUE 0.
           05  WS-BASE             PIC 9(5)V99 COMP-3 VALUE 0.
           05  WS-ENERGY           PIC 9(8)V99 COMP-3 VALUE 0.
           05  WS-FUEL-RATE        PIC S9V99 VALUE 0.
           05  WS-FUEL-AMT         PIC S9(7)V99 COMP-3 VALUE 0.
           05  WS-SUBTOTAL         PIC S9(8)V99 COMP-3 VALUE 0.
           05  WS-DISCOUNT         PIC 9(7)V99 COMP-3 VALUE 0.
           05  WS-TAX              PIC 9(7) VALUE 0.
           05  WS-BILL             PIC 9(8) VALUE 0.
       01  WS-TOTALS.
           05  WS-TOT-USAGE        PIC 9(7) VALUE 0.
           05  WS-TOT-BILLED       PIC 9(7) VALUE 0.
       01  WS-EDIT.
           05  ED-USAGE            PIC Z,ZZZ,ZZ9.
           05  ED-QTY              PIC ZZZ,ZZ9.
           05  ED-RATE             PIC Z9.99.
           05  ED-AMT              PIC ZZ,ZZZ,ZZ9.99.
           05  ED-SIGNED           PIC -,---,--9.99.
           05  ED-TAX              PIC Z,ZZZ,ZZ9.
           05  ED-BILL             PIC $$$,$$$,$$9.
           05  ED-CNT              PIC ZZZ9.
       PROCEDURE DIVISION.
       0000-MAIN.
           DISPLAY "UTILITY BILLING RUN".
           PERFORM 1000-READ-LINE THRU 1000-EXIT
               UNTIL END-OF-INPUT.
           PERFORM 9000-TOTALS.
           IF WS-ERR-CNT > 0
               MOVE 4 TO RETURN-CODE.
           STOP RUN.
       1000-READ-LINE.
           IF WS-LINE-CNT NOT < 200
               DISPLAY "LINE LIMIT REACHED"
               MOVE "Y" TO WS-END-SW
               GO TO 1000-EXIT.
           MOVE SPACES TO WS-INPUT-LINE.
           ACCEPT WS-INPUT-LINE.
           IF WS-INPUT-LINE = SPACES OR IN-CUST-ID = "END"
               MOVE "Y" TO WS-END-SW
               GO TO 1000-EXIT.
           ADD 1 TO WS-LINE-CNT.
           PERFORM 2000-VALIDATE THRU 2000-EXIT.
       1000-EXIT.
           EXIT.
       2000-VALIDATE.
           IF NOT CLASS-VALID
               DISPLAY "CUST " IN-CUST-ID " ERROR: BAD CLASS " IN-CLASS
               ADD 1 TO WS-ERR-CNT
               GO TO 2000-EXIT.
           IF IN-PREV-X NOT NUMERIC OR IN-CURR-X NOT NUMERIC
               DISPLAY "CUST " IN-CUST-ID " ERROR: READING NOT NUMERIC"
               ADD 1 TO WS-ERR-CNT
               GO TO 2000-EXIT.
           IF NOT DISC-FLAG-VALID
               DISPLAY "CUST " IN-CUST-ID " ERROR: BAD DISCOUNT FLAG"
               ADD 1 TO WS-ERR-CNT
               GO TO 2000-EXIT.
      *    A SIX DIGIT METER WRAPS FROM 999999 BACK TO 000000
           IF IN-CURR-9 < IN-PREV-9
               COMPUTE WS-USAGE = 1000000 - IN-PREV-9 + IN-CURR-9
               DISPLAY "CUST " IN-CUST-ID " NOTE: METER ROLLOVER"
           ELSE
               COMPUTE WS-USAGE = IN-CURR-9 - IN-PREV-9.
           IF WS-USAGE > 500000
               DISPLAY "CUST " IN-CUST-ID " ERROR: SUSPECT READING"
               ADD 1 TO WS-ERR-CNT
               GO TO 2000-EXIT.
           PERFORM 3000-PRICE THRU 3900-PRINT.
       2000-EXIT.
           EXIT.
       3000-PRICE.
           MOVE "N" TO WS-MIN-SW.
           IF CLASS-RESID
               MOVE 1 TO WS-C
               MOVE 858.00 TO WS-BASE
               MOVE -1.37 TO WS-FUEL-RATE.
           IF CLASS-COMM
               MOVE 2 TO WS-C
               MOVE 1716.50 TO WS-BASE
               MOVE -0.85 TO WS-FUEL-RATE.
           IF CLASS-INDUS
               MOVE 3 TO WS-C
               MOVE 12870.00 TO WS-BASE
               MOVE 0.42 TO WS-FUEL-RATE.
           MOVE WS-USAGE TO ED-USAGE.
           DISPLAY "CUST " IN-CUST-ID " CLASS " IN-CLASS
               " USAGE " ED-USAGE " KWH".
           MOVE ZERO TO WS-ENERGY WS-PREV-LIMIT.
           MOVE WS-USAGE TO WS-REMAIN.
           PERFORM 3100-TIER-STEP THRU 3100-EXIT
               VARYING WS-T FROM 1 BY 1 UNTIL WS-T > 3.
       3200-ADJUST.
           COMPUTE WS-FUEL-AMT = WS-USAGE * WS-FUEL-RATE.
           COMPUTE WS-SUBTOTAL = WS-BASE + WS-ENERGY + WS-FUEL-AMT.
           MOVE ZERO TO WS-DISCOUNT.
           IF SENIOR-DISCOUNT AND CLASS-RESID
               COMPUTE WS-DISCOUNT ROUNDED = WS-SUBTOTAL * 0.035
               SUBTRACT WS-DISCOUNT FROM WS-SUBTOTAL.
           IF SENIOR-DISCOUNT AND NOT CLASS-RESID
               DISPLAY "  NOTE: DISCOUNT FLAG IGNORED FOR CLASS "
                   IN-CLASS.
      *    TAX IS CUT TO WHOLE YEN, THE BILL IS ROUNDED TO WHOLE YEN
           COMPUTE WS-TAX = WS-SUBTOTAL * 0.10.
           COMPUTE WS-BILL ROUNDED = WS-SUBTOTAL + WS-TAX.
           IF WS-BILL < 1200
               MOVE 1200 TO WS-BILL
               MOVE "Y" TO WS-MIN-SW.
           ADD 1 TO WS-BILL-CNT.
           ADD WS-USAGE TO WS-TOT-USAGE.
           ADD WS-BILL TO WS-TOT-BILLED.
       3900-PRINT.
           MOVE WS-BASE TO ED-AMT.
           DISPLAY "  BASE CHARGE          " ED-AMT.
           MOVE WS-ENERGY TO ED-AMT.
           DISPLAY "  ENERGY CHARGE        " ED-AMT.
           MOVE WS-FUEL-AMT TO ED-SIGNED.
           DISPLAY "  FUEL ADJUSTMENT      " ED-SIGNED.
           IF WS-DISCOUNT > ZERO
               MOVE WS-DISCOUNT TO ED-AMT
               DISPLAY "  SENIOR DISCOUNT      " ED-AMT.
           MOVE WS-TAX TO ED-TAX.
           DISPLAY "  CONSUMPTION TAX      " ED-TAX.
           MOVE WS-BILL TO ED-BILL.
           IF MINIMUM-APPLIED
               DISPLAY "  AMOUNT DUE         " ED-BILL " (MINIMUM)"
           ELSE
               DISPLAY "  AMOUNT DUE         " ED-BILL.
       3100-TIER-STEP.
           IF WS-REMAIN = ZERO
               GO TO 3100-EXIT.
           COMPUTE WS-TIER-WIDTH =
               RT-LIMIT (WS-C, WS-T) - WS-PREV-LIMIT.
           IF WS-REMAIN > WS-TIER-WIDTH
               MOVE WS-TIER-WIDTH TO WS-TIER-QTY
           ELSE
               MOVE WS-REMAIN TO WS-TIER-QTY.
           SUBTRACT WS-TIER-QTY FROM WS-REMAIN.
           COMPUTE WS-TIER-AMT = WS-TIER-QTY * RT-RATE (WS-C, WS-T).
           ADD WS-TIER-AMT TO WS-ENERGY.
           MOVE RT-LIMIT (WS-C, WS-T) TO WS-PREV-LIMIT.
           MOVE WS-TIER-QTY TO ED-QTY.
           MOVE RT-RATE (WS-C, WS-T) TO ED-RATE.
           MOVE WS-TIER-AMT TO ED-AMT.
           DISPLAY "  STEP " WS-T " " ED-QTY " KWH AT " ED-RATE
               " = " ED-AMT.
       3100-EXIT.
           EXIT.
       9000-TOTALS.
           DISPLAY "----------------------------------------".
           MOVE WS-BILL-CNT TO ED-CNT.
           DISPLAY "BILLS PRODUCED   " ED-CNT.
           MOVE WS-ERR-CNT TO ED-CNT.
           DISPLAY "LINES IN ERROR   " ED-CNT.
           MOVE WS-TOT-USAGE TO ED-USAGE.
           DISPLAY "TOTAL USAGE KWH  " ED-USAGE.
           MOVE WS-TOT-BILLED TO ED-BILL.
           DISPLAY "TOTAL BILLED     " ED-BILL.
