       IDENTIFICATION DIVISION.
       PROGRAM-ID. GRADES.
      *****************************************************************
      * EXAM SCORE STATISTICS AND RANKING TABLE.
      * STDIN: ONE STUDENT PER LINE (MAX 30 LINES, 20 STORED),
      *        "END" OR BLANK LINE TERMINATES.
      *   COL 1-10  STUDENT NAME
      *   COL 11-13 SCORE 000-100 (LEADING SPACES ALLOWED) OR "ABS"
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINE.
           05  IN-NAME          PIC X(10).
           05  IN-SCORE-X       PIC X(3).
           05  IN-SCORE REDEFINES IN-SCORE-X PIC 9(3).
           05  FILLER           PIC X(7).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-TABLE.
           05  ST-ENTRY OCCURS 20 TIMES.
               10  ST-NAME      PIC X(10).
               10  ST-SCORE     PIC 9(3).
               10  ST-GRADE     PIC X.
                   88  ST-PASSED    VALUE "A" "B" "C" "D".
       01  WS-SWAP              PIC X(14).
       01  WS-LINE-COUNT        PIC 99 VALUE 0.
       01  WS-COUNT             PIC 99 VALUE 0.
       01  WS-ABSENT            PIC 99 VALUE 0.
       01  WS-ERRORS            PIC 99 VALUE 0.
       01  WS-I                 PIC 99.
       01  WS-J                 PIC 99.
       01  WS-RANK              PIC 99.
       01  WS-SUM               PIC 9(5) VALUE 0.
       01  WS-AVG-INT           PIC 9(3).
       01  WS-AVG-REM           PIC 9(2).
       01  WS-AVG-R             PIC 9(3)V9.
       01  WS-AVG-T             PIC 9(3)V9.
       01  WS-HALF              PIC 99.
       01  WS-ODD               PIC 9.
       01  WS-MEDIAN            PIC 9(3)V9.
       01  WS-PASS              PIC 99 VALUE 0.
       01  WS-PASS-PCT          PIC 9(3)V9.
       01  WS-SPREAD            PIC 9(3).
       01  WS-BAR-LEN           PIC 99.
       01  WS-STARS             PIC X(10) VALUE ALL "*".
       01  WS-SHORT             PIC X(6) JUSTIFIED RIGHT.
       01  WS-KEY               PIC X(5).
       01  ED-RANK              PIC Z9.
       01  ED-SCORE             PIC ZZ9.
       01  ED-AVG               PIC ZZ9.9.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-LINE-COUNT >= 30
               ADD 1 TO WS-LINE-COUNT
               PERFORM 2000-STORE
               PERFORM 1000-READ-LINE
           END-PERFORM
           IF WS-COUNT = 0
               DISPLAY "NO VALID SCORES"
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           PERFORM 3000-SORT
           PERFORM 4000-RANKING
           PERFORM 5000-STATISTICS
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
       2000-STORE.
           IF IN-SCORE-X = "ABS"
               ADD 1 TO WS-ABSENT
               EXIT PARAGRAPH
           END-IF
           IF IN-SCORE-X = SPACES
               DISPLAY "LINE " WS-LINE-COUNT " " IN-NAME
                       " ERROR: MISSING SCORE"
               ADD 1 TO WS-ERRORS
               EXIT PARAGRAPH
           END-IF
           INSPECT IN-SCORE-X REPLACING LEADING SPACE BY "0"
           IF IN-SCORE-X IS NOT NUMERIC
               DISPLAY "LINE " WS-LINE-COUNT " " IN-NAME
                       " ERROR: SCORE NOT NUMERIC"
               ADD 1 TO WS-ERRORS
               EXIT PARAGRAPH
           END-IF
           IF IN-SCORE > 100
               DISPLAY "LINE " WS-LINE-COUNT " " IN-NAME
                       " ERROR: SCORE OVER 100"
               ADD 1 TO WS-ERRORS
               EXIT PARAGRAPH
           END-IF
           IF WS-COUNT >= 20
               DISPLAY "LINE " WS-LINE-COUNT " " IN-NAME
                       " IGNORED: TABLE FULL"
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO WS-COUNT
           MOVE IN-NAME TO ST-NAME (WS-COUNT)
           MOVE IN-SCORE TO ST-SCORE (WS-COUNT)
           ADD IN-SCORE TO WS-SUM
           EVALUATE IN-SCORE
               WHEN 90 THRU 100 MOVE "A" TO ST-GRADE (WS-COUNT)
               WHEN 80 THRU 89  MOVE "B" TO ST-GRADE (WS-COUNT)
               WHEN 70 THRU 79  MOVE "C" TO ST-GRADE (WS-COUNT)
               WHEN 60 THRU 69  MOVE "D" TO ST-GRADE (WS-COUNT)
               WHEN OTHER       MOVE "F" TO ST-GRADE (WS-COUNT)
           END-EVALUATE
           IF ST-PASSED (WS-COUNT)
               ADD 1 TO WS-PASS
           END-IF.
       3000-SORT.
      *    BUBBLE SORT, DESCENDING SCORE; ENTRIES SWAPPED AS GROUPS.
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I >= WS-COUNT
               PERFORM VARYING WS-J FROM 1 BY 1
                       UNTIL WS-J > WS-COUNT - WS-I
                   IF ST-SCORE (WS-J) < ST-SCORE (WS-J + 1)
                       MOVE ST-ENTRY (WS-J) TO WS-SWAP
                       MOVE ST-ENTRY (WS-J + 1) TO ST-ENTRY (WS-J)
                       MOVE WS-SWAP TO ST-ENTRY (WS-J + 1)
                   END-IF
               END-PERFORM
           END-PERFORM.
       4000-RANKING.
           DISPLAY "RK  SHORT NAME       SCR G KEY   BAR"
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > WS-COUNT
               IF WS-I = 1
                   MOVE 1 TO WS-RANK
               ELSE
                   IF ST-SCORE (WS-I) NOT = ST-SCORE (WS-I - 1)
                       MOVE WS-I TO WS-RANK
                   END-IF
               END-IF
               MOVE WS-RANK TO ED-RANK
               MOVE ST-SCORE (WS-I) TO ED-SCORE
      *        10 BYTES INTO 6 RIGHT-JUSTIFIED: LEFT BYTES ARE LOST.
               MOVE ST-NAME (WS-I) TO WS-SHORT
      *        NUMERIC TO ALPHANUMERIC: LEFT-ALIGNED, SPACE-PADDED.
               MOVE ST-SCORE (WS-I) TO WS-KEY
               DIVIDE ST-SCORE (WS-I) BY 10 GIVING WS-BAR-LEN
               IF WS-BAR-LEN = 0
                   DISPLAY ED-RANK " " WS-SHORT " " ST-NAME (WS-I) " "
                       ED-SCORE " " ST-GRADE (WS-I) " " WS-KEY
               ELSE
                   DISPLAY ED-RANK " " WS-SHORT " " ST-NAME (WS-I) " "
                       ED-SCORE " " ST-GRADE (WS-I) " " WS-KEY " "
                       WS-STARS (1:WS-BAR-LEN)
               END-IF
           END-PERFORM.
       5000-STATISTICS.
           DIVIDE WS-SUM BY WS-COUNT GIVING WS-AVG-INT
               REMAINDER WS-AVG-REM
           COMPUTE WS-AVG-R ROUNDED = WS-SUM / WS-COUNT
           COMPUTE WS-AVG-T = WS-SUM / WS-COUNT
           DIVIDE WS-COUNT BY 2 GIVING WS-HALF REMAINDER WS-ODD
           IF WS-ODD = 1
               MOVE ST-SCORE (WS-HALF + 1) TO WS-MEDIAN
           ELSE
               COMPUTE WS-MEDIAN =
                   (ST-SCORE (WS-HALF) + ST-SCORE (WS-HALF + 1)) / 2
           END-IF
           COMPUTE WS-PASS-PCT ROUNDED = WS-PASS / WS-COUNT * 100
           DISPLAY "STUDENTS " WS-COUNT " ABSENT " WS-ABSENT
                   " ERRORS " WS-ERRORS
           DISPLAY "SUM " WS-SUM " QUOTIENT " WS-AVG-INT
                   " REMAINDER " WS-AVG-REM
           MOVE WS-AVG-R TO ED-AVG
           DISPLAY "AVERAGE ROUNDED   " ED-AVG
           MOVE WS-AVG-T TO ED-AVG
           DISPLAY "AVERAGE TRUNCATED " ED-AVG
           MOVE WS-MEDIAN TO ED-AVG
           DISPLAY "MEDIAN            " ED-AVG
           MOVE WS-PASS-PCT TO ED-AVG
           DISPLAY "PASS RATE PERCENT " ED-AVG
           SUBTRACT ST-SCORE (WS-COUNT) FROM ST-SCORE (1)
               GIVING WS-SPREAD
           DISPLAY "HIGH " ST-SCORE (1) " LOW " ST-SCORE (WS-COUNT)
                   " SPREAD " WS-SPREAD.
