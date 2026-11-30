       IDENTIFICATION DIVISION.
       PROGRAM-ID. BANKBAT.
      *****************************************************************
      * BANK ACCOUNT BATCH: DEPOSITS, WITHDRAWALS, FEES, INTEREST.
      * STDIN LINE 1 (HEADER):
      *   COL 1-8 ACCOUNT, 9 SIGN (+/-), 10-18 OPENING BALANCE
      *   9(7)V99, 19-23 OVERDRAFT LIMIT 9(5) (WHOLE UNITS)
      * FOLLOWING LINES (MAX 100, "END" OR BLANK LINE TERMINATES):
      *   COL 1 CODE D=DEPOSIT W=WITHDRAW F=FEE I=INTEREST
      *   COL 2-10 AMOUNT 9(7)V99 (FOR I: RATE IN PERCENT, MAX 20.00)
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-HEADER.
           05  HD-ACCOUNT       PIC X(8).
           05  HD-SIGN          PIC X.
           05  HD-BAL-X         PIC X(9).
           05  HD-BAL REDEFINES HD-BAL-X PIC 9(7)V99.
           05  HD-LIMIT-X       PIC X(5).
           05  HD-LIMIT REDEFINES HD-LIMIT-X PIC 9(5).
           05  FILLER           PIC X(7).
       01  WS-TRAN.
           05  TX-CODE          PIC X.
               88  TX-DEPOSIT       VALUE "D".
               88  TX-WITHDRAW      VALUE "W".
               88  TX-FEE           VALUE "F".
               88  TX-INTEREST      VALUE "I".
           05  TX-AMT-X         PIC X(9).
           05  TX-AMT REDEFINES TX-AMT-X PIC 9(7)V99.
           05  FILLER           PIC X(10).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-BALANCE           PIC S9(7)V99 SIGN IS LEADING SEPARATE.
       01  WS-LIMIT             PIC 9(5).
       01  WS-TEST              PIC S9(8)V99 COMP-3.
       01  WS-INT               PIC S9(7)V99 COMP-3.
       01  WS-NSF-FEE           PIC 9V99 VALUE 5.00.
       01  WS-TRAN-NO           PIC 9(3) VALUE 0.
       01  WS-REJECTS           PIC 9(3) VALUE 0.
       01  WS-OD-COUNT          PIC 9(3) VALUE 0.
       01  WS-TOT-DEP           PIC 9(7)V99 VALUE 0.
       01  WS-TOT-WD            PIC 9(7)V99 VALUE 0.
       01  WS-RESULT            PIC X(12).
       01  ED-AMT               PIC Z,ZZZ,ZZ9.99.
       01  ED-BAL-CR            PIC Z,ZZZ,ZZ9.99CR.
       01  ED-BAL-DB            PIC $$,$$$,$$9.99DB.
       01  ED-BAL-SIGN          PIC +9(7).99.
       PROCEDURE DIVISION.
       0000-MAIN.
           MOVE SPACES TO WS-HEADER
           ACCEPT WS-HEADER
           IF HD-BAL-X IS NOT NUMERIC OR HD-LIMIT-X IS NOT NUMERIC
              OR NOT (HD-SIGN = "+" OR "-")
              OR HD-ACCOUNT = SPACES
               DISPLAY "INVALID HEADER RECORD"
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           MOVE HD-BAL TO WS-BALANCE
           IF HD-SIGN = "-"
               MULTIPLY -1 BY WS-BALANCE
           END-IF
           MOVE HD-LIMIT TO WS-LIMIT
           DISPLAY "ACCOUNT " HD-ACCOUNT " OPENING " WS-BALANCE
                   " LIMIT " WS-LIMIT
           PERFORM 1000-READ-TRAN
           PERFORM UNTIL END-OF-INPUT OR WS-TRAN-NO >= 100
               PERFORM 2000-TRAN THRU 2999-TRAN-EXIT
               PERFORM 1000-READ-TRAN
           END-PERFORM
           PERFORM 3000-SUMMARY
           STOP RUN.
       1000-READ-TRAN.
           MOVE SPACES TO WS-TRAN
           ACCEPT WS-TRAN
           IF WS-TRAN = SPACES OR WS-TRAN (1:3) = "END"
               SET END-OF-INPUT TO TRUE
           END-IF.
       2000-TRAN.
           ADD 1 TO WS-TRAN-NO
           MOVE "OK" TO WS-RESULT
           IF TX-AMT-X IS NOT NUMERIC
               DISPLAY WS-TRAN-NO " " TX-CODE " REJECTED: AMOUNT ["
                       TX-AMT-X "] NOT NUMERIC"
               ADD 1 TO WS-REJECTS
               GO TO 2999-TRAN-EXIT
           END-IF
           IF TX-DEPOSIT
               GO TO 2100-DEPOSIT
           END-IF
           IF TX-INTEREST
               GO TO 2200-INTEREST
           END-IF
           IF TX-FEE
               SUBTRACT TX-AMT FROM WS-BALANCE
                   ON SIZE ERROR MOVE "FEE WAIVED" TO WS-RESULT
               END-SUBTRACT
               GO TO 2900-LOG
           END-IF
           IF TX-WITHDRAW
               GO TO 2300-WITHDRAW
           END-IF
           DISPLAY WS-TRAN-NO " " TX-CODE " REJECTED: UNKNOWN CODE"
           ADD 1 TO WS-REJECTS
           GO TO 2999-TRAN-EXIT.
       2100-DEPOSIT.
           ADD TX-AMT TO WS-BALANCE
               ON SIZE ERROR
                   DISPLAY WS-TRAN-NO " D REJECTED: BALANCE OVERFLOW"
                   ADD 1 TO WS-REJECTS
                   GO TO 2999-TRAN-EXIT
           END-ADD
      *    NO SIZE ERROR CHECK: DEPOSIT TOTAL WRAPS AT 9,999,999.99.
           ADD TX-AMT TO WS-TOT-DEP
           GO TO 2900-LOG.
       2200-INTEREST.
           IF TX-AMT > 20
               DISPLAY WS-TRAN-NO " I REJECTED: RATE OVER 20 PERCENT"
               ADD 1 TO WS-REJECTS
               GO TO 2999-TRAN-EXIT
           END-IF
           IF WS-BALANCE IS NEGATIVE
      *        DEBIT INTEREST AT DOUBLE RATE, TRUNCATED TOWARD ZERO.
               COMPUTE WS-INT = WS-BALANCE * TX-AMT * 2 / 100
               MOVE "OD INTEREST" TO WS-RESULT
           ELSE
               COMPUTE WS-INT ROUNDED = WS-BALANCE * TX-AMT / 100
           END-IF
           ADD WS-INT TO WS-BALANCE
               ON SIZE ERROR
                   DISPLAY WS-TRAN-NO " I REJECTED: BALANCE OVERFLOW"
                   ADD 1 TO WS-REJECTS
                   GO TO 2999-TRAN-EXIT
           END-ADD
           GO TO 2900-LOG.
       2300-WITHDRAW.
           COMPUTE WS-TEST = WS-BALANCE - TX-AMT
           IF WS-TEST < 0 - WS-LIMIT
               ADD 1 TO WS-REJECTS
               MOVE "NSF FEE 5.00" TO WS-RESULT
               SUBTRACT WS-NSF-FEE FROM WS-BALANCE
                   ON SIZE ERROR MOVE "NSF NO FEE" TO WS-RESULT
               END-SUBTRACT
           ELSE
               MOVE WS-TEST TO WS-BALANCE
               ADD TX-AMT TO WS-TOT-WD
               IF WS-BALANCE IS NEGATIVE
                   ADD 1 TO WS-OD-COUNT
                   MOVE "OVERDRAWN" TO WS-RESULT
               END-IF
           END-IF.
      *    2300-WITHDRAW FALLS THROUGH INTO 2900-LOG.
       2900-LOG.
           MOVE TX-AMT TO ED-AMT
           MOVE WS-BALANCE TO ED-BAL-CR
           DISPLAY WS-TRAN-NO " " TX-CODE " " ED-AMT " BAL "
                   WS-BALANCE " " ED-BAL-CR " " WS-RESULT.
       2999-TRAN-EXIT.
           EXIT.
       3000-SUMMARY.
           MOVE WS-BALANCE TO ED-BAL-DB
           MOVE WS-BALANCE TO ED-BAL-SIGN
           DISPLAY "CLOSING BALANCE " ED-BAL-DB " (" ED-BAL-SIGN ")"
           DISPLAY "DEPOSITS " WS-TOT-DEP " WITHDRAWALS " WS-TOT-WD
           DISPLAY "TRANSACTIONS " WS-TRAN-NO " REJECTED " WS-REJECTS
                   " OVERDRAFTS " WS-OD-COUNT
           EVALUATE TRUE
               WHEN WS-REJECTS > 0
                   MOVE 4 TO RETURN-CODE
               WHEN WS-BALANCE IS NEGATIVE
                   MOVE 1 TO RETURN-CODE
               WHEN OTHER
                   MOVE 0 TO RETURN-CODE
           END-EVALUATE.
