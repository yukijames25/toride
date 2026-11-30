       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOYALTY.
      *****************************************************************
      * MEMBER LOYALTY POINT LEDGER                                   *
      * LINE 1    : PROCESSING DATE (YYYYMMDD)                        *
      * LINE 2... : POINT TRANSACTIONS, ANY MEMBER ORDER              *
      * POINTS EXPIRE BY AGE IN MONTHS RELATIVE TO THE PROCESSING DATE*
      * MEMBER NAMES ARRIVE IN SHIFT-JIS AND ARE HANDLED AS BYTES.    *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  HDR-LINE.
           05  HDR-DATE.
               10  HDR-YYYY        PIC 9(4).
               10  HDR-MM          PIC 99.
               10  HDR-DD          PIC 99.
           05  FILLER              PIC X(32).
       01  TXN-LINE.
           05  TXN-MEMBER          PIC X(6).
           05  TXN-NAME            PIC X(16).
           05  TXN-DATE.
               10  TXN-YYYY        PIC 9(4).
               10  TXN-MM          PIC 99.
               10  TXN-DD          PIC 99.
                   88  CUSTOMER-DAY    VALUE 10 20 30.
           05  TXN-TYPE            PIC X.
           05  TXN-AMOUNT-X        PIC X(7).
           05  TXN-AMOUNT REDEFINES TXN-AMOUNT-X PIC 9(7).
           05  TXN-RANK            PIC X.
           05  FILLER              PIC X.
       01  MONTH-DAYS-DATA         PIC X(24)
                                   VALUE "312831303130313130313031".
       01  MONTH-DAYS-TABLE REDEFINES MONTH-DAYS-DATA.
           05  MONTH-DAYS          PIC 99 OCCURS 12 TIMES.
       01  CHK-DATE.
           05  CHK-YYYY            PIC 9(4).
           05  CHK-MM              PIC 99.
           05  CHK-DD              PIC 99.
       01  CHK-DATE-X REDEFINES CHK-DATE PIC X(8).
       01  WS-DATE-OK              PIC X VALUE "N".
           88  DATE-IS-VALID           VALUE "Y".
       01  WS-MAX-DAY              PIC 99 VALUE 0.
       01  WS-Q                    PIC 9(5) VALUE 0.
       01  WS-R4                   PIC 9(3) VALUE 0.
       01  WS-R100                 PIC 9(3) VALUE 0.
       01  WS-R400                 PIC 9(3) VALUE 0.
       01  WS-END                  PIC X VALUE "N".
           88  INPUT-ENDED             VALUE "Y".
       01  WS-TXN-CNT              PIC 9(3) VALUE 0.
       01  WS-ERR-CNT              PIC 9(3) VALUE 0.
       01  WS-MEM-CNT              PIC 9 VALUE 0.
       01  WS-M                    PIC 99 VALUE 0.
       01  WS-AGE-MONTHS           PIC S9(5) VALUE 0.
       01  WS-BASE-PTS             PIC 9(6) VALUE 0.
       01  WS-ODD-YEN              PIC 99 VALUE 0.
       01  WS-PTS                  PIC 9(7) VALUE 0.
       01  WS-NAME-LEN             PIC 99 VALUE 0.
       01  WS-LABEL                PIC X(20) VALUE SPACES.
       01  WS-STATUS-TEXT          PIC X(14) VALUE SPACES.
       01  MEMBER-TABLE.
           05  MEMBER-ENTRY OCCURS 9 TIMES.
               10  MB-ID           PIC X(6).
               10  MB-NAME         PIC X(16).
               10  MB-EARNED       PIC 9(7).
               10  MB-EXPIRED      PIC 9(7).
               10  MB-REDEEMED     PIC 9(7).
               10  MB-BALANCE      PIC S9(7).
       01  WS-ED-PTS               PIC Z,ZZZ,ZZ9.
       01  WS-ED-BAL               PIC -,---,--9.
       PROCEDURE DIVISION.
       MAIN-LOGIC.
           MOVE SPACES TO HDR-LINE
           ACCEPT HDR-LINE
           MOVE HDR-DATE TO CHK-DATE
           PERFORM CHECK-DATE THRU CHECK-DATE-EXIT
           IF NOT DATE-IS-VALID
               DISPLAY "LOYALTY: INVALID PROCESSING DATE [" HDR-DATE "]"
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF
           DISPLAY "POINT LEDGER AS OF " HDR-YYYY "/" HDR-MM "/" HDR-DD
           PERFORM VARYING WS-M FROM 1 BY 1 UNTIL WS-M > 9
               MOVE SPACES TO MB-ID (WS-M) MB-NAME (WS-M)
               MOVE ZERO TO MB-EARNED (WS-M) MB-EXPIRED (WS-M)
                            MB-REDEEMED (WS-M) MB-BALANCE (WS-M)
           END-PERFORM
           PERFORM READ-TXN UNTIL INPUT-ENDED OR WS-TXN-CNT >= 100
           PERFORM PRINT-MEMBER
               VARYING WS-M FROM 1 BY 1 UNTIL WS-M > WS-MEM-CNT
           DISPLAY "TRANSACTIONS " WS-TXN-CNT " ERRORS " WS-ERR-CNT
           IF WS-ERR-CNT > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.

       READ-TXN.
           MOVE SPACES TO TXN-LINE
           ACCEPT TXN-LINE
           IF TXN-LINE = SPACES OR TXN-MEMBER = "EOF"
               SET INPUT-ENDED TO TRUE
           ELSE
               ADD 1 TO WS-TXN-CNT
               PERFORM POST-TXN THRU POST-TXN-EXIT
           END-IF.

       POST-TXN.
           MOVE TXN-DATE TO CHK-DATE
           PERFORM CHECK-DATE THRU CHECK-DATE-EXIT
           IF NOT DATE-IS-VALID
               DISPLAY TXN-MEMBER " ERROR: BAD DATE " CHK-DATE-X
               GO TO POST-TXN-ERROR
           END-IF
           IF TXN-DATE > HDR-DATE
               DISPLAY TXN-MEMBER " ERROR: FUTURE DATED " CHK-DATE-X
               GO TO POST-TXN-ERROR
           END-IF
           IF TXN-AMOUNT-X NOT NUMERIC OR TXN-AMOUNT-X = "0000000"
               DISPLAY TXN-MEMBER " ERROR: BAD AMOUNT"
               GO TO POST-TXN-ERROR
           END-IF
           PERFORM FIND-MEMBER
           IF WS-M > 8
               DISPLAY TXN-MEMBER " ERROR: MEMBER TABLE FULL"
               GO TO POST-TXN-ERROR
           END-IF
           COMPUTE WS-AGE-MONTHS =
               (HDR-YYYY * 12 + HDR-MM) - (TXN-YYYY * 12 + TXN-MM)
           IF TXN-DD > HDR-DD AND WS-AGE-MONTHS > 0
               SUBTRACT 1 FROM WS-AGE-MONTHS
           END-IF
           MOVE SPACES TO WS-STATUS-TEXT
           EVALUATE TXN-TYPE
               WHEN "P"
                   PERFORM EARN-PURCHASE
               WHEN "B"
                   MOVE TXN-AMOUNT TO WS-PTS
                   IF WS-AGE-MONTHS > 6
                       MOVE "EXPIRED" TO WS-STATUS-TEXT
                   END-IF
               WHEN "R"
                   PERFORM REDEEM-POINTS
                   GO TO POST-TXN-EXIT
               WHEN OTHER
                   DISPLAY TXN-MEMBER " ERROR: BAD TYPE " TXN-TYPE
                   GO TO POST-TXN-ERROR
           END-EVALUATE
           IF WS-STATUS-TEXT = "REJECTED"
               GO TO POST-TXN-ERROR
           END-IF
           ADD WS-PTS TO MB-EARNED (WS-M)
           IF WS-STATUS-TEXT = "EXPIRED"
               ADD WS-PTS TO MB-EXPIRED (WS-M)
           ELSE
               ADD WS-PTS TO MB-BALANCE (WS-M)
           END-IF
           MOVE WS-PTS TO WS-ED-PTS
           DISPLAY TXN-MEMBER " " TXN-TYPE " " CHK-DATE-X " PTS "
               WS-ED-PTS " AGE " WS-AGE-MONTHS " " WS-STATUS-TEXT
           GO TO POST-TXN-EXIT.
       POST-TXN-ERROR.
           ADD 1 TO WS-ERR-CNT.
       POST-TXN-EXIT.
           EXIT.

       EARN-PURCHASE.
           DIVIDE TXN-AMOUNT BY 100
               GIVING WS-BASE-PTS REMAINDER WS-ODD-YEN
           EVALUATE TXN-RANK
               WHEN "G"
                   COMPUTE WS-PTS = WS-BASE-PTS * 2
               WHEN "S"
                   COMPUTE WS-PTS = WS-BASE-PTS * 1.5
               WHEN "B"
               WHEN " "
                   MOVE WS-BASE-PTS TO WS-PTS
               WHEN OTHER
                   DISPLAY TXN-MEMBER " ERROR: BAD RANK " TXN-RANK
                   MOVE "REJECTED" TO WS-STATUS-TEXT
           END-EVALUATE
           IF WS-STATUS-TEXT NOT = "REJECTED"
               IF CUSTOMER-DAY
                   ADD WS-BASE-PTS TO WS-PTS
               END-IF
               IF TXN-AMOUNT >= 50000
                   ADD 500 TO WS-PTS
               END-IF
               EVALUATE WS-AGE-MONTHS
                   WHEN 0 THRU 21
                       CONTINUE
                   WHEN 22 THRU 24
                       MOVE "EXPIRES SOON" TO WS-STATUS-TEXT
                   WHEN OTHER
                       MOVE "EXPIRED" TO WS-STATUS-TEXT
               END-EVALUATE
           END-IF.

       REDEEM-POINTS.
           DIVIDE TXN-AMOUNT BY 500 GIVING WS-Q REMAINDER WS-R400
           IF WS-R400 NOT = 0
               DISPLAY TXN-MEMBER " ERROR: REDEEM IN UNITS OF 500"
               ADD 1 TO WS-ERR-CNT
           ELSE
               IF TXN-AMOUNT > MB-BALANCE (WS-M)
                   MOVE MB-BALANCE (WS-M) TO WS-ED-BAL
                   DISPLAY TXN-MEMBER " ERROR: INSUFFICIENT POINTS,"
                       " BALANCE " WS-ED-BAL
                   ADD 1 TO WS-ERR-CNT
               ELSE
                   SUBTRACT TXN-AMOUNT FROM MB-BALANCE (WS-M)
                   ADD TXN-AMOUNT TO MB-REDEEMED (WS-M)
                   MOVE TXN-AMOUNT TO WS-ED-PTS
                   DISPLAY TXN-MEMBER " R " CHK-DATE-X " USED "
                       WS-ED-PTS
               END-IF
           END-IF.

       FIND-MEMBER.
           PERFORM VARYING WS-M FROM 1 BY 1
                   UNTIL WS-M > WS-MEM-CNT
                      OR MB-ID (WS-M) = TXN-MEMBER
               CONTINUE
           END-PERFORM
           IF WS-M > WS-MEM-CNT AND WS-M < 9
               ADD 1 TO WS-MEM-CNT
               MOVE TXN-MEMBER TO MB-ID (WS-M)
               MOVE TXN-NAME TO MB-NAME (WS-M)
           ELSE
               IF WS-M < 9 AND MB-NAME (WS-M) NOT = TXN-NAME
                   DISPLAY TXN-MEMBER " WARNING: NAME DIFFERS ["
                       TXN-NAME (1:10) "] ON FILE ["
                       MB-NAME (WS-M) (1:10) "]"
               END-IF
           END-IF.

       PRINT-MEMBER.
           PERFORM VARYING WS-NAME-LEN FROM 16 BY -1
                   UNTIL WS-NAME-LEN = 0
               IF MB-NAME (WS-M) (WS-NAME-LEN:1) NOT = SPACE
                   EXIT PERFORM
               END-IF
           END-PERFORM
           MOVE SPACES TO WS-LABEL
           IF WS-NAME-LEN = 0
               STRING "(NO NAME) " MB-ID (WS-M) DELIMITED BY SIZE
                   INTO WS-LABEL
           ELSE
               STRING MB-NAME (WS-M) (1:WS-NAME-LEN) "/" MB-ID (WS-M)
                       DELIMITED BY SIZE
                   INTO WS-LABEL
                   ON OVERFLOW
                       DISPLAY MB-ID (WS-M) " NOTE: LABEL TRUNCATED"
               END-STRING
           END-IF
           DISPLAY "MEMBER [" WS-LABEL "] NAME BYTES " WS-NAME-LEN
           MOVE MB-EARNED (WS-M) TO WS-ED-PTS
           DISPLAY "   EARNED   " WS-ED-PTS
           MOVE MB-EXPIRED (WS-M) TO WS-ED-PTS
           DISPLAY "   EXPIRED  " WS-ED-PTS
           MOVE MB-REDEEMED (WS-M) TO WS-ED-PTS
           DISPLAY "   REDEEMED " WS-ED-PTS
           MOVE MB-BALANCE (WS-M) TO WS-ED-BAL
           IF MB-BALANCE (WS-M) >= 10000
               DISPLAY "   BALANCE  " WS-ED-BAL " GOLD CANDIDATE"
           ELSE
               DISPLAY "   BALANCE  " WS-ED-BAL
           END-IF.

       CHECK-DATE.
           MOVE "N" TO WS-DATE-OK
           IF CHK-DATE-X NOT NUMERIC
               GO TO CHECK-DATE-EXIT
           END-IF
           IF CHK-YYYY < 1990 OR CHK-MM < 1 OR CHK-MM > 12
               GO TO CHECK-DATE-EXIT
           END-IF
           MOVE MONTH-DAYS (CHK-MM) TO WS-MAX-DAY
           DIVIDE CHK-YYYY BY 4 GIVING WS-Q REMAINDER WS-R4
           DIVIDE CHK-YYYY BY 100 GIVING WS-Q REMAINDER WS-R100
           DIVIDE CHK-YYYY BY 400 GIVING WS-Q REMAINDER WS-R400
           IF CHK-MM = 2
               IF (WS-R4 = 0 AND WS-R100 NOT = 0) OR WS-R400 = 0
                   MOVE 29 TO WS-MAX-DAY
               END-IF
           END-IF
           IF CHK-DD < 1 OR CHK-DD > WS-MAX-DAY
               GO TO CHECK-DATE-EXIT
           END-IF
           MOVE "Y" TO WS-DATE-OK.
       CHECK-DATE-EXIT.
           EXIT.
