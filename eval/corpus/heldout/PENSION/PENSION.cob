       IDENTIFICATION DIVISION.
       PROGRAM-ID. PENSION.
      *****************************************************************
      * DEFINED CONTRIBUTION PENSION PROJECTION.                      *
      * EACH INPUT LINE IS ONE SCENARIO.  THE FUND IS ROLLED FORWARD  *
      * YEAR BY YEAR TO RETIREMENT, THEN CONVERTED TO A LEVEL MONTHLY *
      * ANNUITY OVER THE CHOSEN PAYOUT PERIOD.                        *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  SCN-LINE.
           05  SCN-ID              PIC X(4).
           05  SCN-AGE-X           PIC X(2).
           05  SCN-AGE REDEFINES SCN-AGE-X PIC 99.
           05  SCN-RETIRE-X        PIC X(2).
           05  SCN-RETIRE REDEFINES SCN-RETIRE-X PIC 99.
           05  SCN-BALANCE-X       PIC X(9).
           05  SCN-BALANCE REDEFINES SCN-BALANCE-X PIC 9(9).
           05  SCN-CONTRIB-X       PIC X(6).
           05  SCN-CONTRIB REDEFINES SCN-CONTRIB-X PIC 9(6).
           05  SCN-RATE-X          PIC X(4).
           05  SCN-RATE REDEFINES SCN-RATE-X PIC 99V99.
           05  SCN-PAYOUT-X        PIC X(2).
           05  SCN-PAYOUT REDEFINES SCN-PAYOUT-X PIC 99.
           05  FILLER              PIC X(11).
       01  WS-CONTROL.
           05  WS-STOP             PIC X VALUE "N".
               88  NO-MORE-INPUT       VALUE "Y".
           05  WS-VALID            PIC X VALUE "Y".
               88  SCENARIO-OK         VALUE "Y".
               88  SCENARIO-BAD        VALUE "N".
           05  WS-OVERFLOW         PIC X VALUE "N".
               88  FUND-OVERFLOW       VALUE "Y".
           05  WS-READ-CNT         PIC 9(3) VALUE 0.
           05  WS-BAD-CNT          PIC 9(3) VALUE 0.
           05  WS-OVER-CNT         PIC 9(3) VALUE 0.
       01  WS-PROJECTION.
           05  WS-YEARS            PIC 99 VALUE 0.
           05  WS-YR               PIC 99 VALUE 0.
           05  WS-QUOT             PIC 99 VALUE 0.
           05  WS-REM              PIC 99 VALUE 0.
           05  WS-MONTHLY          PIC 9(7) VALUE 0.
           05  WS-YEAR-CONTRIB     PIC 9(8) VALUE 0.
           05  WS-BAL-R            PIC 9(9)V99 COMP-3 VALUE 0.
           05  WS-BAL-T            PIC 9(9)V99 COMP-3 VALUE 0.
           05  WS-INT-R            PIC 9(9)V99 COMP-3 VALUE 0.
           05  WS-INT-T            PIC 9(9)V99 COMP-3 VALUE 0.
           05  WS-DIFF             PIC S9(7)V99 COMP-3 VALUE 0.
       01  WS-ANNUITY.
           05  WS-MONTHS           PIC 9(3) VALUE 0.
           05  WS-MRATE            PIC 9V9(8) COMP-3 VALUE 0.
           05  WS-FACTOR           PIC 9(3)V9(8) COMP-3 VALUE 0.
           05  WS-PENSION          PIC 9(8)V99 COMP-3 VALUE 0.
           05  WS-BAL-YEN          PIC 9(9) VALUE 0.
           05  WS-LEVEL            PIC 9(9) VALUE 0.
           05  WS-ODD-YEN          PIC 9(3) VALUE 0.
           05  WS-GRADE            PIC X VALUE SPACE.
       01  WS-OUT.
           05  OUT-BAL             PIC ZZZ,ZZZ,ZZ9.99.
           05  OUT-BAL-T           PIC ZZZ,ZZZ,ZZ9.99.
           05  OUT-CONTRIB         PIC ZZ,ZZZ,ZZ9.
           05  OUT-DIFF            PIC ----,--9.99.
           05  OUT-RATE            PIC Z9.99.
           05  OUT-PENSION         PIC ZZ,ZZZ,ZZ9.99.
           05  OUT-LEVEL           PIC ZZZ,ZZZ,ZZ9.
       PROCEDURE DIVISION.
       0100-MAIN.
           PERFORM 0200-NEXT-SCENARIO
               UNTIL NO-MORE-INPUT OR WS-READ-CNT >= 60.
           DISPLAY "SCENARIOS READ " WS-READ-CNT
               " REJECTED " WS-BAD-CNT
               " OVERFLOWED " WS-OVER-CNT.
           IF WS-BAD-CNT > 0
               MOVE 4 TO RETURN-CODE
           END-IF.
           IF WS-OVER-CNT > 0
               MOVE 16 TO RETURN-CODE
           END-IF.
           STOP RUN.

       0200-NEXT-SCENARIO.
           MOVE SPACES TO SCN-LINE.
           ACCEPT SCN-LINE.
           IF SCN-LINE = SPACES OR SCN-ID = "9999"
               SET NO-MORE-INPUT TO TRUE
           ELSE
               ADD 1 TO WS-READ-CNT
               PERFORM 0300-VALIDATE
               IF SCENARIO-OK
                   PERFORM 1000-ACCUMULATE
                   IF NOT FUND-OVERFLOW
                       PERFORM 2000-ANNUITISE
                   END-IF
               ELSE
                   ADD 1 TO WS-BAD-CNT
               END-IF
           END-IF.

       0300-VALIDATE.
           SET SCENARIO-OK TO TRUE.
           IF SCN-AGE-X NOT NUMERIC OR SCN-RETIRE-X NOT NUMERIC
              OR SCN-BALANCE-X NOT NUMERIC OR SCN-CONTRIB-X NOT NUMERIC
              OR SCN-RATE-X NOT NUMERIC OR SCN-PAYOUT-X NOT NUMERIC
               DISPLAY "SCENARIO " SCN-ID ": NON-NUMERIC FIELD"
               SET SCENARIO-BAD TO TRUE
           ELSE
               IF SCN-AGE < 20 OR SCN-AGE > 69
                   DISPLAY "SCENARIO " SCN-ID ": AGE MUST BE 20-69"
                   SET SCENARIO-BAD TO TRUE
               END-IF
               IF SCN-RETIRE NOT > SCN-AGE OR SCN-RETIRE > 75
                   DISPLAY "SCENARIO " SCN-ID ": BAD RETIREMENT AGE"
                   SET SCENARIO-BAD TO TRUE
               END-IF
               IF SCN-RATE > 15.00
                   DISPLAY "SCENARIO " SCN-ID ": RATE ABOVE 15.00"
                   SET SCENARIO-BAD TO TRUE
               END-IF
               IF SCN-PAYOUT < 5 OR SCN-PAYOUT > 30
                   DISPLAY "SCENARIO " SCN-ID ": PAYOUT MUST BE 5-30"
                   SET SCENARIO-BAD TO TRUE
               END-IF
           END-IF.

       1000-ACCUMULATE.
           MOVE "N" TO WS-OVERFLOW.
           COMPUTE WS-YEARS = SCN-RETIRE - SCN-AGE.
           MOVE SCN-BALANCE TO WS-BAL-R WS-BAL-T.
           MOVE SCN-CONTRIB TO WS-MONTHLY.
           MOVE SCN-RATE TO OUT-RATE.
           DISPLAY "SCENARIO " SCN-ID " AGE " SCN-AGE " TO "
               SCN-RETIRE " AT " OUT-RATE "%".
           PERFORM VARYING WS-YR FROM 1 BY 1 UNTIL WS-YR > WS-YEARS
               COMPUTE WS-YEAR-CONTRIB = WS-MONTHLY * 12
      *        CONTRIBUTIONS EARN HALF A YEAR OF INTEREST ON AVERAGE
               COMPUTE WS-INT-R ROUNDED =
                   (WS-BAL-R + WS-YEAR-CONTRIB / 2) * SCN-RATE / 100
               COMPUTE WS-INT-T =
                   (WS-BAL-T + WS-YEAR-CONTRIB / 2) * SCN-RATE / 100
               ADD WS-YEAR-CONTRIB WS-INT-T TO WS-BAL-T
               ADD WS-YEAR-CONTRIB WS-INT-R TO WS-BAL-R
                   ON SIZE ERROR
                       SET FUND-OVERFLOW TO TRUE
               END-ADD
               IF FUND-OVERFLOW
                   DISPLAY "  YEAR " WS-YR ": FUND EXCEEDS SYSTEM LIMIT"
                   ADD 1 TO WS-OVER-CNT
                   EXIT PERFORM
               END-IF
               DIVIDE WS-YR BY 5 GIVING WS-QUOT REMAINDER WS-REM
               IF WS-REM = 0 OR WS-YR = WS-YEARS
                   MOVE WS-BAL-R TO OUT-BAL
                   MOVE WS-YEAR-CONTRIB TO OUT-CONTRIB
                   DISPLAY "  YEAR " WS-YR " PAID IN " OUT-CONTRIB
                       " FUND " OUT-BAL
               END-IF
      *        CONTRIBUTION STEPS UP 2.5 PERCENT A YEAR, WHOLE YEN
               COMPUTE WS-MONTHLY = WS-MONTHLY * 1.025
           END-PERFORM.
           IF NOT FUND-OVERFLOW
               COMPUTE WS-DIFF = WS-BAL-R - WS-BAL-T
               MOVE WS-BAL-T TO OUT-BAL-T
               MOVE WS-DIFF TO OUT-DIFF
               DISPLAY "  UNROUNDED LEDGER " OUT-BAL-T
                   " DIFFERENCE " OUT-DIFF
           END-IF.

       2000-ANNUITISE.
           COMPUTE WS-MONTHS = SCN-PAYOUT * 12.
           COMPUTE WS-MRATE ROUNDED = SCN-RATE / 1200.
           MOVE 1 TO WS-FACTOR.
           PERFORM WS-MONTHS TIMES
               COMPUTE WS-FACTOR ROUNDED = WS-FACTOR * (1 + WS-MRATE)
           END-PERFORM.
           COMPUTE WS-PENSION ROUNDED =
               WS-BAL-R * WS-MRATE * WS-FACTOR / (WS-FACTOR - 1)
               ON SIZE ERROR
                   COMPUTE WS-PENSION = WS-BAL-R / WS-MONTHS
                   DISPLAY "  NO INTEREST IN PAYOUT - LEVEL SPLIT USED"
           END-COMPUTE.
           MOVE WS-BAL-R TO WS-BAL-YEN.
           DIVIDE WS-BAL-YEN BY WS-MONTHS
               GIVING WS-LEVEL REMAINDER WS-ODD-YEN.
           EVALUATE TRUE
               WHEN WS-PENSION >= 300000
                   MOVE "A" TO WS-GRADE
               WHEN WS-PENSION >= 150000
                   MOVE "B" TO WS-GRADE
               WHEN WS-PENSION >= 50000
                   MOVE "C" TO WS-GRADE
               WHEN OTHER
                   MOVE "D" TO WS-GRADE
           END-EVALUATE.
           MOVE WS-PENSION TO OUT-PENSION.
           MOVE WS-LEVEL TO OUT-LEVEL.
           DISPLAY "  MONTHLY PENSION " OUT-PENSION " FOR "
               WS-MONTHS " MONTHS  GRADE " WS-GRADE.
           DISPLAY "  CAPITAL ONLY    " OUT-LEVEL " ODD YEN "
               WS-ODD-YEN " FACTOR " WS-FACTOR.
