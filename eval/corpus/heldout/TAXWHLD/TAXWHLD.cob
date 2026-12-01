       IDENTIFICATION DIVISION.
       PROGRAM-ID. TAXWHLD.
      *****************************************************************
      * MONTHLY PAYROLL - INCOME TAX WITHHOLDING                      *
      *   PAYROLL.DAT  IN : EMPLOYEE GROSS PAY AND ADJUSTMENTS        *
      *   PAYSLIP.DAT  OUT: NET PAY INTERFACE                         *
      * SOCIAL INSURANCE USES THE "50 SEN" RULE: A FRACTION OF 0.50   *
      * YEN OR LESS IS DROPPED, ANYTHING ABOVE IS RAISED TO 1 YEN.    *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT PAYROLL-FILE ASSIGN TO "PAYROLL.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FS-IN.
           SELECT PAYSLIP-FILE ASSIGN TO "PAYSLIP.DAT"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  PAYROLL-FILE.
       01  PAYROLL-REC.
           05  PR-EMP              PIC X(6).
           05  PR-NAME             PIC X(14).
           05  PR-GROSS-X          PIC X(8).
           05  PR-GROSS REDEFINES PR-GROSS-X PIC 9(8).
           05  PR-DEPS-X           PIC X(2).
           05  PR-DEPS REDEFINES PR-DEPS-X PIC 99.
           05  PR-ADJ-AREA.
               10  PR-ADJ-SIGN     PIC X.
               10  PR-ADJ-DIGITS   PIC X(7).
           05  PR-ADJ REDEFINES PR-ADJ-AREA
                                   PIC S9(7) SIGN LEADING SEPARATE.
           05  PR-STATUS           PIC X.
               88  ST-REGULAR          VALUE "R".
               88  ST-PART-TIME        VALUE "P".
               88  ST-EXEMPT           VALUE "X".
       FD  PAYSLIP-FILE.
       01  PAYSLIP-REC.
           05  PS-EMP              PIC X(6).
           05  PS-NAME             PIC X(14).
           05  PS-GROSS            PIC 9(8).
           05  PS-SOCIAL           PIC 9(7).
           05  PS-TAX              PIC 9(7).
           05  PS-NET              PIC S9(8) SIGN LEADING SEPARATE.
           05  PS-RATE             PIC 99V9.
       WORKING-STORAGE SECTION.
       01  WS-FS-IN                PIC XX.
       01  WS-AT-END               PIC X VALUE "N".
       01  WS-COUNTS.
           05  WS-IN-CNT           PIC 9(5) VALUE 0.
           05  WS-OUT-CNT          PIC 9(5) VALUE 0.
           05  WS-ERR-CNT          PIC 9(5) VALUE 0.
           05  WS-NEG-CNT          PIC 9(5) VALUE 0.
       01  WS-PAY.
           05  WS-SOC-RAW          PIC 9(7)V9(5) VALUE 0.
           05  WS-SOC              PIC 9(7) VALUE 0.
           05  WS-SOC-FRAC         PIC V9(5) VALUE 0.
           05  WS-DEP-DED          PIC 9(7) VALUE 0.
           05  WS-TAXABLE          PIC S9(8) VALUE 0.
           05  WS-THOUSANDS        PIC 9(5) VALUE 0.
           05  WS-BASE-TAX         PIC S9(8)V99 VALUE 0.
           05  WS-TAX              PIC 9(7) VALUE 0.
           05  WS-NET              PIC S9(8) VALUE 0.
           05  WS-EFF-RATE         PIC 99V9 VALUE 0.
           05  WS-BRACKET          PIC 9 VALUE 0.
       01  WS-CONTROL-TOTALS.
           05  WS-TOT-GROSS        PIC 9(10) VALUE 0.
           05  WS-TOT-TAX          PIC 9(9) VALUE 0.
           05  WS-TOT-NET          PIC S9(9) VALUE 0.
       01  WS-DETAIL.
           05  DT-EMP              PIC X(6).
           05  FILLER              PIC X VALUE SPACE.
           05  DT-NAME             PIC X(14).
           05  DT-GROSS            PIC ZZ,ZZZ,ZZ9.
           05  DT-SOCIAL           PIC Z,ZZZ,ZZ9.
           05  DT-TAX              PIC Z,ZZZ,ZZ9.
           05  FILLER              PIC X VALUE SPACE.
           05  DT-BRACKET          PIC 9.
           05  DT-ADJ              PIC ++,+++,++9.
           05  DT-NET              PIC ---,---,--9.
           05  FILLER              PIC X VALUE SPACE.
           05  DT-RATE             PIC Z9.9.
           05  DT-PCT              PIC X VALUE "%".
       PROCEDURE DIVISION.
       0000-MAIN.
           OPEN INPUT PAYROLL-FILE.
           IF WS-FS-IN NOT = "00"
               DISPLAY "TAXWHLD: PAYROLL.DAT OPEN FAILED " WS-FS-IN
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF.
           OPEN OUTPUT PAYSLIP-FILE.
           PERFORM 1000-READ.
           PERFORM 2000-EMPLOYEE THRU 2000-EXIT
               UNTIL WS-AT-END = "Y".
           CLOSE PAYROLL-FILE PAYSLIP-FILE.
           DISPLAY "RECORDS IN " WS-IN-CNT " OUT " WS-OUT-CNT
               " ERRORS " WS-ERR-CNT.
           DISPLAY "GROSS CONTROL TOTAL " WS-TOT-GROSS.
           DISPLAY "TAX CONTROL TOTAL   " WS-TOT-TAX.
           DISPLAY "NET CONTROL TOTAL   " WS-TOT-NET.
           IF WS-ERR-CNT > 0
               MOVE 8 TO RETURN-CODE
           ELSE
               IF WS-NEG-CNT > 0
                   MOVE 4 TO RETURN-CODE
               END-IF
           END-IF.
           STOP RUN.

       1000-READ.
           MOVE SPACES TO PAYROLL-REC.
           READ PAYROLL-FILE
               AT END
                   MOVE "Y" TO WS-AT-END
               NOT AT END
                   ADD 1 TO WS-IN-CNT
           END-READ.

       2000-EMPLOYEE.
           IF PR-ADJ-SIGN = SPACE
               MOVE "+" TO PR-ADJ-SIGN.
           IF PR-ADJ-DIGITS = SPACES
               MOVE ZEROS TO PR-ADJ-DIGITS.
           IF PR-GROSS-X NUMERIC AND PR-DEPS-X NUMERIC
              AND PR-ADJ-DIGITS NUMERIC
               NEXT SENTENCE
           ELSE
               DISPLAY PR-EMP " ** NON-NUMERIC DATA **"
               GO TO 2000-ERROR.
           IF PR-ADJ-SIGN NOT = "+" AND PR-ADJ-SIGN NOT = "-"
               DISPLAY PR-EMP " ** BAD ADJUSTMENT SIGN **"
               GO TO 2000-ERROR.
           IF NOT (ST-REGULAR OR ST-PART-TIME OR ST-EXEMPT)
               DISPLAY PR-EMP " ** UNKNOWN STATUS " PR-STATUS " **"
               GO TO 2000-ERROR.
           IF PR-DEPS > 15
               DISPLAY PR-EMP " ** TOO MANY DEPENDENTS **"
               GO TO 2000-ERROR.
           PERFORM 3000-SOCIAL-INSURANCE.
           PERFORM 4000-INCOME-TAX.
           COMPUTE WS-NET = PR-GROSS - WS-SOC - WS-TAX + PR-ADJ.
           IF WS-NET NEGATIVE
               ADD 1 TO WS-NEG-CNT
               DISPLAY PR-EMP " WARNING: NET PAY IS NEGATIVE".
           COMPUTE WS-EFF-RATE ROUNDED = WS-TAX * 100 / PR-GROSS
               ON SIZE ERROR
                   MOVE ZERO TO WS-EFF-RATE
           END-COMPUTE.
           PERFORM 5000-OUTPUT.
           GO TO 2000-NEXT.
       2000-ERROR.
           ADD 1 TO WS-ERR-CNT.
       2000-NEXT.
           PERFORM 1000-READ.
       2000-EXIT.
           EXIT.

       3000-SOCIAL-INSURANCE.
           EVALUATE TRUE
               WHEN ST-REGULAR
                   COMPUTE WS-SOC-RAW = PR-GROSS * 0.14385
               WHEN ST-PART-TIME
                   COMPUTE WS-SOC-RAW = PR-GROSS * 0.006
               WHEN OTHER
                   MOVE ZERO TO WS-SOC-RAW
           END-EVALUATE.
           MOVE WS-SOC-RAW TO WS-SOC.
           MOVE WS-SOC-RAW TO WS-SOC-FRAC.
           IF WS-SOC-FRAC > 0.50
               ADD 1 TO WS-SOC
           END-IF.

       4000-INCOME-TAX.
           COMPUTE WS-DEP-DED = PR-DEPS * 31667.
           COMPUTE WS-TAXABLE = PR-GROSS - WS-SOC - WS-DEP-DED.
           IF WS-TAXABLE NEGATIVE
               MOVE ZERO TO WS-TAXABLE
           END-IF.
      *    TAXABLE PAY IS CUT DOWN TO A MULTIPLE OF 1,000 YEN
           DIVIDE WS-TAXABLE BY 1000 GIVING WS-THOUSANDS.
           MULTIPLY WS-THOUSANDS BY 1000 GIVING WS-TAXABLE.
           EVALUATE TRUE
               WHEN ST-EXEMPT
                   MOVE 0 TO WS-BRACKET
                   MOVE ZERO TO WS-BASE-TAX
               WHEN WS-TAXABLE <= 162000
                   MOVE 1 TO WS-BRACKET
                   COMPUTE WS-BASE-TAX = WS-TAXABLE * 0.05
               WHEN WS-TAXABLE <= 275000
                   MOVE 2 TO WS-BRACKET
                   COMPUTE WS-BASE-TAX = WS-TAXABLE * 0.10 - 8125
               WHEN WS-TAXABLE <= 579000
                   MOVE 3 TO WS-BRACKET
                   COMPUTE WS-BASE-TAX = WS-TAXABLE * 0.20 - 35625
               WHEN WS-TAXABLE <= 750000
                   MOVE 4 TO WS-BRACKET
                   COMPUTE WS-BASE-TAX = WS-TAXABLE * 0.23 - 53000
               WHEN WS-TAXABLE <= 1500000
                   MOVE 5 TO WS-BRACKET
                   COMPUTE WS-BASE-TAX = WS-TAXABLE * 0.33 - 128000
               WHEN OTHER
                   MOVE 6 TO WS-BRACKET
                   COMPUTE WS-BASE-TAX = WS-TAXABLE * 0.40 - 233000
           END-EVALUATE.
      *    RECONSTRUCTION SURTAX OF 2.1 PERCENT, FRACTIONS DROPPED
           COMPUTE WS-TAX = WS-BASE-TAX * 1.021.

       5000-OUTPUT.
           MOVE PR-EMP TO DT-EMP PS-EMP.
           MOVE PR-NAME TO DT-NAME PS-NAME.
           MOVE PR-GROSS TO DT-GROSS PS-GROSS.
           MOVE WS-SOC TO DT-SOCIAL PS-SOCIAL.
           MOVE WS-TAX TO DT-TAX PS-TAX.
           MOVE WS-BRACKET TO DT-BRACKET.
           MOVE PR-ADJ TO DT-ADJ.
           MOVE WS-NET TO DT-NET PS-NET.
           MOVE WS-EFF-RATE TO DT-RATE PS-RATE.
           DISPLAY WS-DETAIL.
           WRITE PAYSLIP-REC.
           ADD 1 TO WS-OUT-CNT.
           ADD PR-GROSS TO WS-TOT-GROSS.
           ADD WS-TAX TO WS-TOT-TAX.
           ADD WS-NET TO WS-TOT-NET.
