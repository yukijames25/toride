       IDENTIFICATION DIVISION.
       PROGRAM-ID. INTEREST.
      *****************************************************************
      * SIMPLE AND COMPOUND INTEREST CALCULATOR.
      * STDIN: ONE REQUEST PER LINE, "END" OR BLANK LINE TERMINATES.
      *   COL 1     KIND   S=SIMPLE C=COMPOUND
      *   COL 2-10  PRINCIPAL 9(7)V99
      *   COL 11-15 ANNUAL RATE IN PERCENT 9(2)V9(3)
      *   COL 16-17 YEARS 01-50
      *   COL 18    COMPOUNDING A=ANNUAL S=SEMI Q=QUARTER M=MONTH
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINE.
           05  IN-KIND          PIC X.
               88  KIND-SIMPLE      VALUE "S".
               88  KIND-COMPOUND    VALUE "C".
           05  IN-PRIN-X        PIC X(9).
           05  IN-PRIN REDEFINES IN-PRIN-X PIC 9(7)V99.
           05  IN-RATE-X        PIC X(5).
           05  IN-RATE REDEFINES IN-RATE-X PIC 9(2)V9(3).
           05  IN-YEARS-X       PIC X(2).
           05  IN-YEARS REDEFINES IN-YEARS-X PIC 99.
           05  IN-FREQ          PIC X.
               88  FREQ-ANNUAL      VALUE "A" " ".
               88  FREQ-SEMI        VALUE "S".
               88  FREQ-QUARTER     VALUE "Q".
               88  FREQ-MONTH       VALUE "M".
           05  FILLER           PIC X(12).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-OVF-SW            PIC X VALUE "N".
           88  OVERFLOWED           VALUE "Y".
       01  WS-REQ-COUNT         PIC 9(3) VALUE 0.
       01  WS-ERR-COUNT         PIC 9(3) VALUE 0.
       01  WS-PER-YEAR          PIC 9(2).
       01  WS-PERIODS           PIC 9(3).
       01  WS-P                 PIC 9(3).
       01  WS-PERIOD-RATE       PIC 9V9(6)    COMP-3.
       01  WS-INT-R             PIC 9(9)V99   COMP-3.
       01  WS-INT-T             PIC 9(9)V99   COMP-3.
       01  WS-BAL-R             PIC 9(9)V99   COMP-3.
       01  WS-BAL-T             PIC 9(9)V99   COMP-3.
       01  WS-DIFF              PIC S9(9)V99  COMP-3.
       01  WS-EARNED            PIC 9(9)V99   COMP-3.
       01  WS-LEGACY-INT        PIC 9(5)V99.
       01  WS-DOUBLE-YRS        PIC 9(3).
       01  ED-AMT               PIC ZZZ,ZZZ,ZZ9.99.
       01  ED-AMT2              PIC ZZZ,ZZZ,ZZ9.99.
       01  ED-DIFF              PIC +++,++9.99.
       01  ED-RATE              PIC Z9.999.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-REQ-COUNT >= 20
               ADD 1 TO WS-REQ-COUNT
               PERFORM 2000-PROCESS
               PERFORM 1000-READ-LINE
           END-PERFORM
           DISPLAY "REQUESTS: " WS-REQ-COUNT " ERRORS: " WS-ERR-COUNT
           IF WS-ERR-COUNT > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       1000-READ-LINE.
           MOVE SPACES TO WS-LINE
           ACCEPT WS-LINE
           IF WS-LINE = SPACES OR WS-LINE (1:3) = "END"
               SET END-OF-INPUT TO TRUE
           END-IF.
       2000-PROCESS.
           IF IN-PRIN-X IS NOT NUMERIC OR IN-RATE-X IS NOT NUMERIC
              OR IN-YEARS-X IS NOT NUMERIC
               DISPLAY "REQ " WS-REQ-COUNT ": NON-NUMERIC INPUT"
               ADD 1 TO WS-ERR-COUNT
           ELSE
               IF IN-YEARS < 1 OR IN-YEARS > 50
                   DISPLAY "REQ " WS-REQ-COUNT ": YEARS MUST BE 01-50"
                   ADD 1 TO WS-ERR-COUNT
               ELSE
                   EVALUATE TRUE
                       WHEN KIND-SIMPLE
                           PERFORM 3000-SIMPLE
                       WHEN KIND-COMPOUND
                           PERFORM 4000-COMPOUND
                       WHEN OTHER
                           DISPLAY "REQ " WS-REQ-COUNT
                                   ": UNKNOWN KIND [" IN-KIND "]"
                           ADD 1 TO WS-ERR-COUNT
                   END-EVALUATE
               END-IF
           END-IF.
       3000-SIMPLE.
           MOVE IN-RATE TO ED-RATE
           COMPUTE WS-INT-R ROUNDED =
                   IN-PRIN * IN-RATE / 100 * IN-YEARS
           COMPUTE WS-INT-T =
                   IN-PRIN * IN-RATE / 100 * IN-YEARS
           MOVE WS-INT-R TO ED-AMT
           MOVE WS-INT-T TO ED-AMT2
           DISPLAY "REQ " WS-REQ-COUNT ": SIMPLE " ED-RATE "% "
                   IN-YEARS "Y"
           DISPLAY "  INTEREST ROUNDED  " ED-AMT
           DISPLAY "  INTEREST TRUNCATED" ED-AMT2
           MOVE WS-INT-R TO WS-EARNED
           PERFORM 5000-EXTRAS.
       4000-COMPOUND.
           EVALUATE TRUE
               WHEN FREQ-ANNUAL   MOVE 1  TO WS-PER-YEAR
               WHEN FREQ-SEMI     MOVE 2  TO WS-PER-YEAR
               WHEN FREQ-QUARTER  MOVE 4  TO WS-PER-YEAR
               WHEN FREQ-MONTH    MOVE 12 TO WS-PER-YEAR
               WHEN OTHER
                   DISPLAY "REQ " WS-REQ-COUNT
                           ": BAD FREQUENCY, ANNUAL ASSUMED"
                   MOVE 1 TO WS-PER-YEAR
           END-EVALUATE
           COMPUTE WS-PERIODS = IN-YEARS * WS-PER-YEAR
      *    STORED PERIOD RATE IS TRUNCATED TO 6 DECIMAL PLACES.
           COMPUTE WS-PERIOD-RATE = IN-RATE / 100 / WS-PER-YEAR
           MOVE IN-PRIN TO WS-BAL-R WS-BAL-T
           MOVE "N" TO WS-OVF-SW
           PERFORM VARYING WS-P FROM 1 BY 1
                   UNTIL WS-P > WS-PERIODS OR OVERFLOWED
               COMPUTE WS-INT-R ROUNDED =
                       WS-BAL-R * IN-RATE / 100 / WS-PER-YEAR
               COMPUTE WS-INT-T = WS-BAL-T * WS-PERIOD-RATE
               ADD WS-INT-T TO WS-BAL-T
                   ON SIZE ERROR SET OVERFLOWED TO TRUE
               END-ADD
               ADD WS-INT-R TO WS-BAL-R
                   ON SIZE ERROR SET OVERFLOWED TO TRUE
               END-ADD
           END-PERFORM
           MOVE IN-RATE TO ED-RATE
           DISPLAY "REQ " WS-REQ-COUNT ": COMPOUND " ED-RATE "% "
                   IN-YEARS "Y PERIODS " WS-PERIODS
           IF OVERFLOWED
               SUBTRACT 1 FROM WS-P
               DISPLAY "  BALANCE OVERFLOW IN PERIOD " WS-P
               ADD 1 TO WS-ERR-COUNT
           ELSE
               MOVE WS-BAL-R TO ED-AMT
               MOVE WS-BAL-T TO ED-AMT2
               COMPUTE WS-DIFF = WS-BAL-R - WS-BAL-T
               MOVE WS-DIFF TO ED-DIFF
               DISPLAY "  BALANCE ROUNDED   " ED-AMT
               DISPLAY "  BALANCE TRUNCATED " ED-AMT2
               DISPLAY "  DIFFERENCE        " ED-DIFF
               COMPUTE WS-EARNED = WS-BAL-R - IN-PRIN
               PERFORM 5000-EXTRAS
           END-IF.
       5000-EXTRAS.
      *    LEGACY 7-DIGIT REPORT FIELD: HIGH-ORDER DIGITS ARE LOST.
           MOVE WS-EARNED TO WS-LEGACY-INT
           DISPLAY "  LEGACY INTEREST FIELD " WS-LEGACY-INT
           IF IN-RATE = ZERO
               DISPLAY "  RULE OF 72: NOT APPLICABLE"
           ELSE
               COMPUTE WS-DOUBLE-YRS = 72 / IN-RATE
                   ON SIZE ERROR MOVE 999 TO WS-DOUBLE-YRS
               END-COMPUTE
               DISPLAY "  RULE OF 72 YEARS TO DOUBLE: " WS-DOUBLE-YRS
           END-IF.
