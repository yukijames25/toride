       IDENTIFICATION DIVISION.
       PROGRAM-ID. DATECHK.
      *****************************************************************
      * DATE VALIDATION, DAY OF WEEK AND DAY COUNT BETWEEN TWO DATES.
      * STDIN: ONE PAIR PER LINE (MAX 30), "END" OR BLANK LINE
      *        TERMINATES.
      *   COL 1-8  FIRST DATE  YYYYMMDD (1900-2099)
      *   COL 9-16 SECOND DATE YYYYMMDD (OPTIONAL)
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINE.
           05  IN-DATE1         PIC X(8).
           05  IN-DATE2         PIC X(8).
           05  FILLER           PIC X(8).
       01  WS-DATE-X            PIC X(8).
       01  WS-DATE-R REDEFINES WS-DATE-X.
           05  DT-YEAR          PIC 9(4).
           05  DT-MONTH         PIC 99.
               88  MONTH-VALID      VALUE 1 THRU 12.
           05  DT-DAY           PIC 99.
       01  WS-DIM-VALUES        PIC X(24)
                                VALUE "312831303130313130313031".
       01  WS-DIM-TABLE REDEFINES WS-DIM-VALUES.
           05  WS-DIM           PIC 99 OCCURS 12 TIMES.
       01  WS-DOW-VALUES        PIC X(21)
                                VALUE "MONTUEWEDTHUFRISATSUN".
       01  WS-DOW-TABLE REDEFINES WS-DOW-VALUES.
           05  WS-DOW           PIC X(3) OCCURS 7 TIMES.
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-VALID-SW          PIC X.
           88  DATE-VALID           VALUE "Y".
           88  DATE-INVALID         VALUE "N".
       01  WS-LEAP-SW           PIC X.
           88  LEAP-YEAR            VALUE "Y".
       01  WS-LINE-NO           PIC 99 VALUE 0.
       01  WS-ERRORS            PIC 99 VALUE 0.
       01  WS-Q                 PIC 9(4).
       01  WS-R4                PIC 9(3).
       01  WS-R100              PIC 9(3).
       01  WS-R400              PIC 9(3).
       01  WS-Y1                PIC 9(4).
       01  WS-L4                PIC 9(4).
       01  WS-L100              PIC 9(4).
       01  WS-L400              PIC 9(4).
       01  WS-MAX-DAY           PIC 99.
       01  WS-M                 PIC 99.
       01  WS-SERIAL            PIC 9(6).
       01  WS-SERIAL-1          PIC 9(6).
       01  WS-DOW-IX            PIC 9.
           88  WEEKEND              VALUE 6 7.
       01  WS-DIFF              PIC S9(6).
       01  WS-ABS-DIFF          PIC 9(6).
       01  WS-WEEKS             PIC 9(5).
       01  WS-DAYS              PIC 9.
       01  WS-TEXT              PIC X(10).
       01  WS-NOTE              PIC X(16).
       01  ED-DIFF              PIC +ZZZ,ZZ9.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-LINE-NO >= 30
               ADD 1 TO WS-LINE-NO
               PERFORM 2000-PAIR
               PERFORM 1000-READ-LINE
           END-PERFORM
           DISPLAY "LINES " WS-LINE-NO " INVALID DATES " WS-ERRORS
           IF WS-ERRORS > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       1000-READ-LINE.
           MOVE SPACES TO WS-LINE
           ACCEPT WS-LINE
           IF WS-LINE = SPACES OR WS-LINE (1:3) = "END"
               SET END-OF-INPUT TO TRUE
           END-IF.
       2000-PAIR.
           MOVE IN-DATE1 TO WS-DATE-X
           PERFORM 3000-CHECK-DATE
           IF DATE-INVALID
               EXIT PARAGRAPH
           END-IF
           MOVE WS-SERIAL TO WS-SERIAL-1
           IF IN-DATE2 = SPACES
               EXIT PARAGRAPH
           END-IF
           MOVE IN-DATE2 TO WS-DATE-X
           PERFORM 3000-CHECK-DATE
           IF DATE-INVALID
               EXIT PARAGRAPH
           END-IF
           COMPUTE WS-DIFF = WS-SERIAL - WS-SERIAL-1
           MOVE WS-DIFF TO ED-DIFF WS-ABS-DIFF
           DIVIDE WS-ABS-DIFF BY 7 GIVING WS-WEEKS REMAINDER WS-DAYS
           EVALUATE TRUE ALSO TRUE
               WHEN WS-DIFF = 0 ALSO ANY
                   MOVE "SAME DAY" TO WS-NOTE
               WHEN WS-DIFF > 0 ALSO WS-ABS-DIFF > 365
                   MOVE "OVER A YEAR ON" TO WS-NOTE
               WHEN WS-DIFF > 0 ALSO WS-ABS-DIFF <= 365
                   MOVE "LATER" TO WS-NOTE
               WHEN WS-DIFF < 0 ALSO WS-ABS-DIFF > 365
                   MOVE "OVER A YEAR BACK" TO WS-NOTE
               WHEN OTHER
                   MOVE "EARLIER" TO WS-NOTE
           END-EVALUATE
           DISPLAY "  DAYS " ED-DIFF " (" WS-DIFF ") = " WS-WEEKS
                   " WEEKS " WS-DAYS " DAYS " WS-NOTE.
       3000-CHECK-DATE.
           SET DATE-VALID TO TRUE
           MOVE "N" TO WS-LEAP-SW
           IF WS-DATE-X IS NOT NUMERIC
               DISPLAY WS-LINE-NO " [" WS-DATE-X "] NOT NUMERIC"
               SET DATE-INVALID TO TRUE
           ELSE
               IF DT-YEAR < 1900 OR DT-YEAR > 2099
                   DISPLAY WS-LINE-NO " [" WS-DATE-X "] BAD YEAR"
                   SET DATE-INVALID TO TRUE
               ELSE
                   IF NOT MONTH-VALID
                       DISPLAY WS-LINE-NO " [" WS-DATE-X "] BAD MONTH"
                       SET DATE-INVALID TO TRUE
                   END-IF
               END-IF
           END-IF
           IF DATE-VALID
               DIVIDE DT-YEAR BY 4 GIVING WS-Q REMAINDER WS-R4
               DIVIDE DT-YEAR BY 100 GIVING WS-Q REMAINDER WS-R100
               DIVIDE DT-YEAR BY 400 GIVING WS-Q REMAINDER WS-R400
               IF WS-R4 = 0 AND (WS-R100 NOT = 0 OR WS-R400 = 0)
                   SET LEAP-YEAR TO TRUE
               END-IF
               MOVE WS-DIM (DT-MONTH) TO WS-MAX-DAY
               IF LEAP-YEAR AND DT-MONTH = 2
                   ADD 1 TO WS-MAX-DAY
               END-IF
               IF DT-DAY < 1 OR DT-DAY > WS-MAX-DAY
                   DISPLAY WS-LINE-NO " [" WS-DATE-X "] BAD DAY, MAX "
                           WS-MAX-DAY
                   SET DATE-INVALID TO TRUE
               END-IF
           END-IF
           IF DATE-VALID
               PERFORM 4000-SERIAL-AND-REPORT
           ELSE
               ADD 1 TO WS-ERRORS
           END-IF.
       4000-SERIAL-AND-REPORT.
      *    LEAP DAYS BEFORE THIS YEAR.  EACH QUOTIENT MUST BE CUT TO
      *    AN INTEGER, SO THREE DIVIDE STATEMENTS ARE USED INSTEAD OF
      *    ONE COMPUTE (WHICH WOULD KEEP THE FRACTIONS).
           SUBTRACT 1 FROM DT-YEAR GIVING WS-Y1
           DIVIDE WS-Y1 BY 4 GIVING WS-L4
           DIVIDE WS-Y1 BY 100 GIVING WS-L100
           DIVIDE WS-Y1 BY 400 GIVING WS-L400
           COMPUTE WS-SERIAL = (DT-YEAR - 1900) * 365
                             + WS-L4 - WS-L100 + WS-L400 - 460
                             + DT-DAY
           PERFORM VARYING WS-M FROM 1 BY 1 UNTIL WS-M >= DT-MONTH
               ADD WS-DIM (WS-M) TO WS-SERIAL
           END-PERFORM
           IF LEAP-YEAR AND DT-MONTH > 2
               ADD 1 TO WS-SERIAL
           END-IF
           COMPUTE WS-DOW-IX = FUNCTION MOD (WS-SERIAL - 1, 7) + 1
           EVALUATE DT-MONTH ALSO DT-DAY
               WHEN 1 ALSO 1 THRU 3
                   MOVE "NEW YEAR" TO WS-TEXT
               WHEN 5 ALSO 3 THRU 5
                   MOVE "GOLDEN WK" TO WS-TEXT
               WHEN 12 ALSO 29 THRU 31
                   MOVE "YEAR END" TO WS-TEXT
               WHEN 2 ALSO 29
                   MOVE "LEAP DAY" TO WS-TEXT
               WHEN OTHER
                   IF WEEKEND
                       MOVE "WEEKEND" TO WS-TEXT
                   ELSE
                       MOVE "BUSINESS" TO WS-TEXT
                   END-IF
           END-EVALUATE
           DISPLAY WS-LINE-NO " " DT-YEAR "/" DT-MONTH "/" DT-DAY " "
                   WS-DOW (WS-DOW-IX) " SERIAL " WS-SERIAL " "
                   WS-TEXT.
