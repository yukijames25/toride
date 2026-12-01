       IDENTIFICATION DIVISION.
       PROGRAM-ID. COMMCALC.
      *****************************************************************
      *  MONTHLY SALES COMMISSION RUN                                 *
      *  INPUT  : SALESREP.DAT  (ONE RECORD PER REPRESENTATIVE)       *
      *  OUTPUT : COMMPAY.DAT   (PAYMENT INTERFACE RECORDS)           *
      *           REGISTER ON SYSOUT                                  *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT REP-FILE ASSIGN TO "SALESREP.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-REP-STATUS.
           SELECT PAY-FILE ASSIGN TO "COMMPAY.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-PAY-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  REP-FILE.
       01  REP-RECORD.
           05  REP-ID              PIC X(5).
           05  REP-NAME            PIC X(12).
           05  REP-SALES-AREA.
               10  REP-SALES-DIGITS PIC X(9).
               10  REP-SALES-SIGN  PIC X.
           05  REP-SALES REDEFINES REP-SALES-AREA
                                   PIC S9(7)V99
                                   SIGN IS TRAILING SEPARATE.
           05  REP-QUOTA-X         PIC X(7).
           05  REP-QUOTA REDEFINES REP-QUOTA-X PIC 9(7).
           05  REP-TENURE-X        PIC X(2).
           05  REP-TENURE REDEFINES REP-TENURE-X PIC 99.
       FD  PAY-FILE.
       01  PAY-RECORD.
           05  PAY-ID              PIC X(5).
           05  PAY-AMOUNT          PIC S9(6)V99
                                   SIGN IS LEADING SEPARATE.
           05  PAY-ATTAIN          PIC 9(3)V9.
           05  PAY-FLAGS           PIC X(3).
       WORKING-STORAGE SECTION.
       77  WS-REP-STATUS           PIC XX VALUE SPACES.
       77  WS-PAY-STATUS           PIC XX VALUE SPACES.
       77  WS-EOF                  PIC X VALUE "N".
           88  REP-EOF                 VALUE "Y".
       77  WS-RECS-READ            PIC 9(5) COMP VALUE 0.
       77  WS-RECS-BAD             PIC 9(5) COMP VALUE 0.
       77  WS-B                    PIC 9 VALUE 0.
      *    MARGINAL COMMISSION BRACKETS: CEILING AND PERCENT
       01  BRACKET-DATA.
           05  FILLER              PIC X(12) VALUE "100000002500".
           05  FILLER              PIC X(12) VALUE "300000004000".
           05  FILLER              PIC X(12) VALUE "700000006250".
           05  FILLER              PIC X(12) VALUE "999999908125".
       01  BRACKET-TABLE REDEFINES BRACKET-DATA.
           05  BRACKET OCCURS 4 TIMES.
               10  BR-CEILING      PIC 9(7).
               10  BR-PERCENT      PIC 99V999.
       01  WS-CALC.
           05  WS-SALES            PIC S9(7)V99 COMP-3 VALUE 0.
           05  WS-FLOOR            PIC 9(7) VALUE 0.
           05  WS-SLICE            PIC S9(7)V99 COMP-3 VALUE 0.
           05  WS-SLICE-COMM       PIC S9(6)V99 COMP-3 VALUE 0.
           05  WS-COMM             PIC S9(6)V99 COMP-3 VALUE 0.
           05  WS-TENURE-MULT      PIC 9V99 VALUE 0.
           05  WS-ATTAIN           PIC 9(3)V9 VALUE 0.
           05  WS-FLAGS.
               10  WS-FLAG-BONUS   PIC X.
               10  WS-FLAG-CAP     PIC X.
               10  WS-FLAG-CLAW    PIC X.
       01  WS-TOTALS.
           05  WS-TOT-SALES        PIC S9(7)V99 VALUE 0.
           05  WS-TOT-COMM         PIC S9(6)V99 VALUE 0.
           05  WS-TOT-OVERFLOW     PIC X VALUE "N".
       01  WS-LINE.
           05  LN-ID               PIC X(5).
           05  FILLER              PIC X VALUE SPACE.
           05  LN-NAME             PIC X(12).
           05  LN-SALES            PIC Z,ZZZ,ZZ9.99CR.
           05  FILLER              PIC X VALUE SPACE.
           05  LN-ATTAIN           PIC ZZ9.9.
           05  FILLER              PIC X(2) VALUE "% ".
           05  LN-COMM             PIC ZZZ,ZZ9.99DB.
           05  FILLER              PIC X VALUE SPACE.
           05  LN-FLAGS            PIC X(3).
       01  WS-TOT-EDIT             PIC --,---,--9.99.
       PROCEDURE DIVISION.
       A000-MAINLINE SECTION.
       A000-START.
           OPEN INPUT REP-FILE.
           IF WS-REP-STATUS NOT = "00"
               DISPLAY "COMMCALC: CANNOT OPEN SALESREP.DAT, STATUS "
                   WS-REP-STATUS
               MOVE 12 TO RETURN-CODE
               STOP RUN.
           OPEN OUTPUT PAY-FILE.
           DISPLAY "REP   NAME               SALES     ATT%"
               "     COMMISSION FLG".
           PERFORM B000-READ-REP.
           PERFORM C000-PROCESS-REP UNTIL REP-EOF.
           PERFORM E000-FINISH.
           STOP RUN.
       B000-READ-REP SECTION.
       B000-START.
           MOVE SPACES TO REP-RECORD.
           READ REP-FILE
               AT END MOVE "Y" TO WS-EOF
               NOT AT END ADD 1 TO WS-RECS-READ
           END-READ.
       B000-EXIT.
           EXIT.
       C000-PROCESS-REP SECTION.
       C000-START.
           IF REP-SALES-DIGITS NOT NUMERIC
              OR (REP-SALES-SIGN NOT = "+" AND REP-SALES-SIGN NOT = "-")
              OR REP-QUOTA-X NOT NUMERIC
              OR REP-TENURE-X NOT NUMERIC
               DISPLAY REP-ID " *** INVALID RECORD SKIPPED ***"
               ADD 1 TO WS-RECS-BAD
               GO TO C000-NEXT.
           MOVE REP-SALES TO WS-SALES.
           MOVE SPACES TO WS-FLAGS.
           MOVE ZERO TO WS-COMM WS-FLOOR.
           IF WS-SALES NEGATIVE
               PERFORM D200-CLAWBACK
           ELSE
               PERFORM D100-BRACKETS
                   VARYING WS-B FROM 1 BY 1 UNTIL WS-B > 4
               PERFORM D300-TENURE-AND-BONUS.
           PERFORM D400-WRITE-OUT.
       C000-NEXT.
           PERFORM B000-READ-REP.
       C000-EXIT.
           EXIT.
       D000-RULES SECTION.
       D100-BRACKETS.
           IF WS-SALES > WS-FLOOR
               IF WS-SALES > BR-CEILING (WS-B)
                   COMPUTE WS-SLICE = BR-CEILING (WS-B) - WS-FLOOR
               ELSE
                   COMPUTE WS-SLICE = WS-SALES - WS-FLOOR
               END-IF
               COMPUTE WS-SLICE-COMM ROUNDED =
                   WS-SLICE * BR-PERCENT (WS-B) / 100
               ADD WS-SLICE-COMM TO WS-COMM
           END-IF.
           MOVE BR-CEILING (WS-B) TO WS-FLOOR.
       D200-CLAWBACK.
      *    RETURNS EXCEEDING SALES: RECOVER AT THE FIRST BRACKET RATE,
      *    FRACTIONS OF A YEN ARE DROPPED IN THE REP'S FAVOUR
           COMPUTE WS-COMM = WS-SALES * BR-PERCENT (1) / 100.
           MOVE "R" TO WS-FLAG-CLAW.
           MOVE ZERO TO WS-ATTAIN.
       D300-TENURE-AND-BONUS.
           EVALUATE REP-TENURE
               WHEN 0 THRU 1
                   MOVE 1.00 TO WS-TENURE-MULT
               WHEN 2 THRU 4
                   MOVE 1.05 TO WS-TENURE-MULT
               WHEN 5 THRU 9
                   MOVE 1.10 TO WS-TENURE-MULT
               WHEN OTHER
                   MOVE 1.15 TO WS-TENURE-MULT
           END-EVALUATE.
           COMPUTE WS-COMM ROUNDED = WS-COMM * WS-TENURE-MULT.
           COMPUTE WS-ATTAIN ROUNDED = WS-SALES * 100 / REP-QUOTA
               ON SIZE ERROR
                   MOVE 999.9 TO WS-ATTAIN
           END-COMPUTE.
           IF WS-ATTAIN >= 120.0 AND REP-QUOTA > 0
               ADD 50000 TO WS-COMM
               MOVE "B" TO WS-FLAG-BONUS.
           IF WS-COMM > 500000
               MOVE 500000 TO WS-COMM
               MOVE "C" TO WS-FLAG-CAP.
       D400-WRITE-OUT.
           MOVE REP-ID TO LN-ID PAY-ID.
           MOVE REP-NAME TO LN-NAME.
           MOVE WS-SALES TO LN-SALES.
           MOVE WS-ATTAIN TO LN-ATTAIN PAY-ATTAIN.
           MOVE WS-COMM TO LN-COMM PAY-AMOUNT.
           MOVE WS-FLAGS TO LN-FLAGS PAY-FLAGS.
           DISPLAY WS-LINE.
           WRITE PAY-RECORD.
      *    SALES TOTAL IS A PLAIN ADD; COMMISSION TOTAL IS GUARDED
           ADD WS-SALES TO WS-TOT-SALES.
           ADD WS-COMM TO WS-TOT-COMM
               ON SIZE ERROR
                   MOVE "Y" TO WS-TOT-OVERFLOW
           END-ADD.
       E000-FINISH SECTION.
       E000-START.
           CLOSE REP-FILE PAY-FILE.
           DISPLAY "RECORDS READ    " WS-RECS-READ.
           DISPLAY "RECORDS SKIPPED " WS-RECS-BAD.
           MOVE WS-TOT-SALES TO WS-TOT-EDIT.
           DISPLAY "TOTAL SALES      " WS-TOT-EDIT.
           MOVE WS-TOT-COMM TO WS-TOT-EDIT.
           DISPLAY "TOTAL COMMISSION " WS-TOT-EDIT.
           IF WS-TOT-OVERFLOW = "Y"
               DISPLAY "*** COMMISSION TOTAL OVERFLOWED ***"
               MOVE 8 TO RETURN-CODE
           ELSE
               IF WS-RECS-BAD > 0
                   MOVE 4 TO RETURN-CODE.
       E000-EXIT.
           EXIT.
