       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL.
      *****************************************************************
      * WEEKLY PAYROLL REGISTER.
      * STDIN: ONE EMPLOYEE PER LINE, "END" OR BLANK LINE TERMINATES.
      *   COL 1-5  EMPLOYEE ID
      *   COL 6    TYPE  H=HOURLY S=SALARIED P=PART-TIME
      *   COL 7-10 HOURS WORKED 9(3)V9
      *   COL 11-16 HOURLY RATE 9(4)V99
      *   COL 17   DEPENDENTS 0-9
      *   COL 18   UNION MEMBER Y/N
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINE.
           05  IN-ID            PIC X(5).
           05  IN-TYPE          PIC X.
               88  TYPE-HOURLY      VALUE "H".
               88  TYPE-SALARY      VALUE "S".
               88  TYPE-PART        VALUE "P".
               88  TYPE-VALID       VALUE "H" "S" "P".
           05  IN-HOURS-X       PIC X(4).
           05  IN-HOURS REDEFINES IN-HOURS-X PIC 9(3)V9.
           05  IN-RATE-X        PIC X(6).
           05  IN-RATE REDEFINES IN-RATE-X PIC 9(4)V99.
           05  IN-DEP-X         PIC X.
           05  IN-DEP REDEFINES IN-DEP-X PIC 9.
           05  IN-UNION         PIC X.
               88  UNION-MEMBER     VALUE "Y".
               88  UNION-VALID      VALUE "Y" "N" " ".
           05  FILLER           PIC X(22).
       01  WS-SWITCHES.
           05  WS-EOF-SW        PIC X VALUE "N".
               88  END-OF-INPUT     VALUE "Y".
           05  WS-REC-SW        PIC X VALUE "Y".
               88  REC-OK           VALUE "Y".
               88  REC-BAD          VALUE "N".
       01  WS-COUNTERS.
           05  WS-LINE-COUNT    PIC 9(3) VALUE 0.
           05  WS-PAID-COUNT    PIC 9(3) VALUE 0.
           05  WS-ERR-COUNT     PIC 9(3) VALUE 0.
       01  WS-WORK.
           05  WS-REG-HOURS     PIC 9(3)V9   COMP-3.
           05  WS-OT1-HOURS     PIC 9(3)V9   COMP-3.
           05  WS-OT2-HOURS     PIC 9(3)V9   COMP-3.
           05  WS-GROSS         PIC 9(5)V99  COMP-3.
           05  WS-TAX-PCT       PIC 99V9.
           05  WS-TAX           PIC 9(5)V99  COMP-3.
           05  WS-PENSION       PIC 9(5)V99  COMP-3.
           05  WS-DUES          PIC 9(3)V99  COMP-3.
           05  WS-NET           PIC S9(5)V99 COMP-3.
           05  WS-OT-PCT        PIC 9(3).
           05  WS-TOT-GROSS     PIC 9(6)V99  COMP-3 VALUE 0.
           05  WS-TOT-NET       PIC S9(7)V99 COMP-3 VALUE 0.
       01  WS-EDIT.
           05  ED-GROSS         PIC ZZ,ZZ9.99.
           05  ED-TAX           PIC ZZ,ZZ9.99.
           05  ED-PENSION       PIC Z,ZZ9.99.
           05  ED-NET           PIC ---,--9.99.
           05  ED-TOT-GROSS     PIC $$$$,$$9.99.
           05  ED-TOT-NET       PIC Z,ZZZ,ZZ9.99-.
       PROCEDURE DIVISION.
       0000-MAIN.
           DISPLAY "PAYROLL REGISTER"
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-LINE-COUNT >= 50
               ADD 1 TO WS-LINE-COUNT
               PERFORM 2000-VALIDATE
               IF REC-OK
                   PERFORM 3000-CALC-GROSS
               END-IF
               IF REC-OK
                   PERFORM 4000-DEDUCTIONS
                   PERFORM 5000-PRINT-LINE
               ELSE
                   ADD 1 TO WS-ERR-COUNT
               END-IF
               PERFORM 1000-READ-LINE
           END-PERFORM
           PERFORM 9000-TOTALS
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
       2000-VALIDATE.
           SET REC-OK TO TRUE
           IF NOT TYPE-VALID
               DISPLAY IN-ID " ERROR: BAD TYPE [" IN-TYPE "]"
               SET REC-BAD TO TRUE
           END-IF
           IF IN-HOURS-X IS NOT NUMERIC OR IN-RATE-X IS NOT NUMERIC
               DISPLAY IN-ID " ERROR: HOURS/RATE NOT NUMERIC"
               SET REC-BAD TO TRUE
           ELSE
               IF IN-HOURS > 168.0
                   DISPLAY IN-ID " ERROR: HOURS OVER 168"
                   SET REC-BAD TO TRUE
               END-IF
               IF IN-RATE = ZERO
                   DISPLAY IN-ID " ERROR: ZERO RATE"
                   SET REC-BAD TO TRUE
               END-IF
           END-IF
           IF IN-DEP-X = SPACE
               MOVE "0" TO IN-DEP-X
           END-IF
           IF IN-DEP-X IS NOT NUMERIC
               DISPLAY IN-ID " ERROR: BAD DEPENDENTS"
               SET REC-BAD TO TRUE
           END-IF
           IF NOT UNION-VALID
               DISPLAY IN-ID " ERROR: BAD UNION FLAG"
               SET REC-BAD TO TRUE
           END-IF.
       3000-CALC-GROSS.
           MOVE ZERO TO WS-REG-HOURS WS-OT1-HOURS WS-OT2-HOURS
           MOVE ZERO TO WS-OT-PCT
           EVALUATE TRUE
               WHEN TYPE-SALARY
                   MOVE 40 TO WS-REG-HOURS
               WHEN TYPE-PART
                   IF IN-HOURS > 30
                       DISPLAY IN-ID " WARNING: PART-TIME CAPPED AT 30"
                       MOVE 30 TO WS-REG-HOURS
                   ELSE
                       MOVE IN-HOURS TO WS-REG-HOURS
                   END-IF
               WHEN IN-HOURS > 60
                   MOVE 40 TO WS-REG-HOURS
                   MOVE 20 TO WS-OT1-HOURS
                   COMPUTE WS-OT2-HOURS = IN-HOURS - 60
               WHEN IN-HOURS > 40
                   MOVE 40 TO WS-REG-HOURS
                   COMPUTE WS-OT1-HOURS = IN-HOURS - 40
               WHEN OTHER
                   MOVE IN-HOURS TO WS-REG-HOURS
           END-EVALUATE
           COMPUTE WS-GROSS ROUNDED =
                   WS-REG-HOURS * IN-RATE
                 + WS-OT1-HOURS * IN-RATE * 1.5
                 + WS-OT2-HOURS * IN-RATE * 2
               ON SIZE ERROR
                   DISPLAY IN-ID " ERROR: GROSS PAY OVERFLOW"
                   SET REC-BAD TO TRUE
           END-COMPUTE
           IF REC-OK AND TYPE-HOURLY AND IN-HOURS > 0
               COMPUTE WS-OT-PCT =
                   (WS-OT1-HOURS + WS-OT2-HOURS) / IN-HOURS * 100
           END-IF.
       4000-DEDUCTIONS.
           EVALUATE WS-GROSS ALSO IN-DEP
               WHEN 0 THRU 499.99 ALSO ANY
                   MOVE 0 TO WS-TAX-PCT
               WHEN 500 THRU 1499.99 ALSO 0 THRU 2
                   MOVE 10 TO WS-TAX-PCT
               WHEN 500 THRU 1499.99 ALSO 3 THRU 9
                   MOVE 7.5 TO WS-TAX-PCT
               WHEN 1500 THRU 3999.99 ALSO 0
                   MOVE 20 TO WS-TAX-PCT
               WHEN 1500 THRU 3999.99 ALSO 1 THRU 4
                   MOVE 17.5 TO WS-TAX-PCT
               WHEN 1500 THRU 3999.99 ALSO ANY
                   MOVE 15 TO WS-TAX-PCT
               WHEN OTHER
                   MOVE 30 TO WS-TAX-PCT
           END-EVALUATE
      *    TAX IS TRUNCATED TO THE CENT, PENSION IS ROUNDED.
           COMPUTE WS-TAX = WS-GROSS * WS-TAX-PCT / 100
           COMPUTE WS-PENSION ROUNDED = WS-GROSS * 0.0915
           IF UNION-MEMBER
               MOVE 12.50 TO WS-DUES
           ELSE
               MOVE ZERO TO WS-DUES
           END-IF
           COMPUTE WS-NET = WS-GROSS - WS-TAX - WS-PENSION - WS-DUES
           ADD 1 TO WS-PAID-COUNT
      *    NO SIZE ERROR CHECK: THE GROSS TOTAL WRAPS AT 999,999.99.
           ADD WS-GROSS TO WS-TOT-GROSS
           ADD WS-NET TO WS-TOT-NET.
       5000-PRINT-LINE.
           MOVE WS-GROSS TO ED-GROSS
           MOVE WS-TAX TO ED-TAX
           MOVE WS-PENSION TO ED-PENSION
           MOVE WS-NET TO ED-NET
           DISPLAY IN-ID " " IN-TYPE " GROSS " ED-GROSS
                   " TAX " ED-TAX " PEN " ED-PENSION
                   " NET " ED-NET " OT% " WS-OT-PCT
           IF WS-NET IS NEGATIVE
               DISPLAY IN-ID " WARNING: NEGATIVE NET PAY " WS-NET
           END-IF.
       9000-TOTALS.
           MOVE WS-TOT-GROSS TO ED-TOT-GROSS
           MOVE WS-TOT-NET TO ED-TOT-NET
           DISPLAY "EMPLOYEES PAID: " WS-PAID-COUNT
                   "  REJECTED: " WS-ERR-COUNT
           DISPLAY "TOTAL GROSS: " ED-TOT-GROSS
           DISPLAY "TOTAL NET:   " ED-TOT-NET.
