       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOANAMT.
      *****************************************************************
      * LOAN AMORTIZATION SCHEDULE (MAX 3 LOANS PER RUN).
      * STDIN: ONE LOAN PER LINE, "END" OR BLANK LINE TERMINATES.
      *   COL 1-9   PRINCIPAL 9(7)V99
      *   COL 10-13 ANNUAL RATE IN PERCENT 9(2)V99
      *   COL 14-16 TERM IN MONTHS 001-036
      *   COL 17    METHOD L=LEVEL PAYMENT P=EQUAL PRINCIPAL
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINE.
           05  IN-PRIN-X        PIC X(9).
           05  IN-PRIN REDEFINES IN-PRIN-X PIC 9(7)V99.
           05  IN-RATE-X        PIC X(4).
           05  IN-RATE REDEFINES IN-RATE-X PIC 9(2)V99.
           05  IN-MONTHS-X      PIC X(3).
           05  IN-MONTHS REDEFINES IN-MONTHS-X PIC 9(3).
           05  IN-METHOD        PIC X.
               88  METHOD-LEVEL     VALUE "L".
               88  METHOD-EQUAL     VALUE "P".
           05  FILLER           PIC X(13).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-LOAN-SW           PIC X.
           88  LOAN-OK              VALUE "Y".
           88  LOAN-BAD             VALUE "N".
       01  WS-LOAN-NO           PIC 9 VALUE 0.
       01  WS-ERRORS            PIC 9 VALUE 0.
       01  WS-M                 PIC 9(3).
       01  WS-MRATE             PIC V9(6)      COMP-3.
       01  WS-FACTOR            PIC 9(3)V9(9)  COMP-3.
       01  WS-BALANCE           PIC S9(7)V99   COMP-3.
       01  WS-PAYMENT           PIC 9(7)V99    COMP-3.
       01  WS-LEVEL-PAY         PIC 9(7)V99    COMP-3.
       01  WS-INTEREST          PIC 9(7)V99    COMP-3.
       01  WS-INT-ALT           PIC 9(7)V99    COMP-3.
       01  WS-PRIN-PART         PIC S9(7)V99   COMP-3.
       01  WS-FIXED-PART        PIC 9(7)V99    COMP-3.
       01  WS-PRIN-REM          PIC 9(3)V99    COMP-3.
       01  WS-TOT-PAID          PIC 9(8)V99    COMP-3.
       01  WS-TOT-INT           PIC 9(8)V99    COMP-3.
       01  WS-TOT-ALT           PIC 9(8)V99    COMP-3.
       01  WS-INT-DIFF          PIC S9(8)V99   COMP-3.
       01  ED-M                 PIC ZZ9.
       01  ED-PAY               PIC Z,ZZZ,ZZ9.99.
       01  ED-INT               PIC Z,ZZZ,ZZ9.99.
       01  ED-PRIN              PIC Z,ZZZ,ZZ9.99-.
       01  ED-BAL               PIC Z,ZZZ,ZZ9.99.
       01  ED-TOTAL             PIC ZZ,ZZZ,ZZ9.99.
       01  ED-DIFF              PIC +ZZ,ZZ9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-LOAN-NO >= 3
               ADD 1 TO WS-LOAN-NO
               PERFORM 2000-LOAN
               PERFORM 1000-READ-LINE
           END-PERFORM
           IF WS-LOAN-NO = 0
               DISPLAY "NO LOAN REQUESTS"
               MOVE 8 TO RETURN-CODE
           ELSE
               IF WS-ERRORS > 0
                   MOVE 4 TO RETURN-CODE
               END-IF
           END-IF
           STOP RUN.
       1000-READ-LINE.
           MOVE SPACES TO WS-LINE
           ACCEPT WS-LINE
           IF WS-LINE = SPACES OR WS-LINE (1:3) = "END"
               SET END-OF-INPUT TO TRUE
           END-IF.
       2000-LOAN.
           SET LOAN-OK TO TRUE
           IF IN-PRIN-X IS NOT NUMERIC OR IN-RATE-X IS NOT NUMERIC
              OR IN-MONTHS-X IS NOT NUMERIC
               DISPLAY "LOAN " WS-LOAN-NO ": NON-NUMERIC INPUT"
               SET LOAN-BAD TO TRUE
           ELSE
               IF IN-PRIN = ZERO
                   DISPLAY "LOAN " WS-LOAN-NO ": ZERO PRINCIPAL"
                   SET LOAN-BAD TO TRUE
               END-IF
               IF IN-MONTHS < 1 OR IN-MONTHS > 36
                   DISPLAY "LOAN " WS-LOAN-NO ": TERM MUST BE 1-36"
                   SET LOAN-BAD TO TRUE
               END-IF
           END-IF
           IF NOT (METHOD-LEVEL OR METHOD-EQUAL)
               DISPLAY "LOAN " WS-LOAN-NO ": METHOD MUST BE L OR P"
               SET LOAN-BAD TO TRUE
           END-IF
           IF LOAN-OK
               MOVE IN-PRIN TO WS-BALANCE
      *        STORED MONTHLY RATE IS TRUNCATED TO 6 DECIMAL PLACES.
               COMPUTE WS-MRATE = IN-RATE / 1200
               MOVE ZERO TO WS-TOT-PAID WS-TOT-INT WS-TOT-ALT
               IF METHOD-LEVEL
                   PERFORM 3000-LEVEL-PAYMENT
               ELSE
                   DIVIDE IN-PRIN BY IN-MONTHS GIVING WS-FIXED-PART
                       REMAINDER WS-PRIN-REM
                   DISPLAY "LOAN " WS-LOAN-NO " EQUAL PRINCIPAL "
                           WS-FIXED-PART " REMAINDER " WS-PRIN-REM
               END-IF
           END-IF
           IF LOAN-OK
               DISPLAY " MO      PAYMENT     INTEREST     PRINCIPAL"
                       "       BALANCE"
               PERFORM 4000-MONTH VARYING WS-M FROM 1 BY 1
                       UNTIL WS-M > IN-MONTHS OR LOAN-BAD
           END-IF
           IF LOAN-OK
               PERFORM 5000-LOAN-TOTALS
           ELSE
               ADD 1 TO WS-ERRORS
           END-IF.
       3000-LEVEL-PAYMENT.
           IF IN-RATE = ZERO
               DIVIDE IN-PRIN BY IN-MONTHS GIVING WS-LEVEL-PAY ROUNDED
           ELSE
               MOVE 1 TO WS-FACTOR
               PERFORM IN-MONTHS TIMES
                   COMPUTE WS-FACTOR ROUNDED =
                           WS-FACTOR * (1 + IN-RATE / 1200)
               END-PERFORM
               COMPUTE WS-LEVEL-PAY ROUNDED =
                   IN-PRIN * (IN-RATE / 1200) * WS-FACTOR
                           / (WS-FACTOR - 1)
                   ON SIZE ERROR
                       DISPLAY "LOAN " WS-LOAN-NO ": PAYMENT OVERFLOW"
                       SET LOAN-BAD TO TRUE
               END-COMPUTE
           END-IF
           IF LOAN-OK
               MOVE WS-LEVEL-PAY TO ED-PAY
               DISPLAY "LOAN " WS-LOAN-NO " LEVEL PAYMENT " ED-PAY
           END-IF.
       4000-MONTH.
           COMPUTE WS-INTEREST ROUNDED = WS-BALANCE * IN-RATE / 1200
           COMPUTE WS-INT-ALT = WS-BALANCE * WS-MRATE
           IF METHOD-LEVEL
               COMPUTE WS-PRIN-PART = WS-LEVEL-PAY - WS-INTEREST
           ELSE
               MOVE WS-FIXED-PART TO WS-PRIN-PART
           END-IF
      *    THE LAST INSTALMENT CLEARS WHATEVER BALANCE IS LEFT.
           IF WS-M = IN-MONTHS OR WS-PRIN-PART > WS-BALANCE
               MOVE WS-BALANCE TO WS-PRIN-PART
           END-IF
           COMPUTE WS-PAYMENT = WS-PRIN-PART + WS-INTEREST
               ON SIZE ERROR
                   DISPLAY "LOAN " WS-LOAN-NO ": PAYMENT OVERFLOW"
                           " IN MONTH " WS-M
                   SET LOAN-BAD TO TRUE
           END-COMPUTE
           IF LOAN-OK
               SUBTRACT WS-PRIN-PART FROM WS-BALANCE
               ADD WS-PAYMENT TO WS-TOT-PAID
               ADD WS-INTEREST TO WS-TOT-INT
               ADD WS-INT-ALT TO WS-TOT-ALT
               MOVE WS-M TO ED-M
               MOVE WS-PAYMENT TO ED-PAY
               MOVE WS-INTEREST TO ED-INT
               MOVE WS-PRIN-PART TO ED-PRIN
               MOVE WS-BALANCE TO ED-BAL
               DISPLAY ED-M " " ED-PAY " " ED-INT " " ED-PRIN " "
                       ED-BAL
           END-IF.
       5000-LOAN-TOTALS.
           MOVE WS-TOT-PAID TO ED-TOTAL
           DISPLAY "TOTAL PAID      " ED-TOTAL
           MOVE WS-TOT-INT TO ED-TOTAL
           DISPLAY "TOTAL INTEREST  " ED-TOTAL
           COMPUTE WS-INT-DIFF = WS-TOT-INT - WS-TOT-ALT
           MOVE WS-INT-DIFF TO ED-DIFF
           DISPLAY "VS TRUNCATED MONTHLY RATE " WS-MRATE ": " ED-DIFF.
