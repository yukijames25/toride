       IDENTIFICATION DIVISION.
       PROGRAM-ID. INSPREM.
      *----------------------------------------------------------------
      * LIFE INSURANCE PREMIUM RATING
      * ONE APPLICATION PER INPUT LINE.  THE RATE PER 1,000 OF COVER
      * DEPENDS ON AGE BAND AND SMOKER STATUS, THEN PLAN, SEX, SIZE
      * AND PAYMENT MODE FACTORS ARE APPLIED.
      *----------------------------------------------------------------
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  APP-LINE.
           05  APP-POLICY          PIC X(8).
           05  APP-AGE-X           PIC X(3).
           05  APP-SEX             PIC X.
               88  SEX-MALE            VALUE "M".
               88  SEX-FEMALE          VALUE "F".
           05  APP-SMOKER          PIC X.
               88  SMOKER-VALID        VALUE "Y" "N".
           05  APP-PLAN            PIC X(2).
           05  APP-COVER-X         PIC X(9).
           05  APP-MODE            PIC X.
               88  MODE-ANNUAL         VALUE "A".
               88  MODE-SEMI           VALUE "S".
               88  MODE-MONTHLY        VALUE "M".
           05  APP-RIDERS-X        PIC X.
           05  FILLER              PIC X(14).
       01  WS-FLAGS.
           05  WS-DONE-FLAG        PIC X VALUE "N".
               88  WS-DONE             VALUE "Y".
           05  WS-RESULT           PIC X VALUE SPACE.
               88  APP-ACCEPTED        VALUE "A".
               88  APP-DECLINED        VALUE "D".
               88  APP-REFERRED        VALUE "R".
               88  APP-INVALID         VALUE "E".
       01  WS-NUMERICS.
           05  WS-LINES            PIC 9(3) COMP VALUE 0.
           05  WS-AGE              PIC 9(3) VALUE 0.
           05  WS-COVER            PIC 9(9) VALUE 0.
           05  WS-RIDERS           PIC 9 VALUE 0.
           05  WS-UNITS            PIC 9(6) VALUE 0.
           05  WS-RATE             PIC 9(2)V9(3) COMP-3 VALUE 0.
           05  WS-PLAN-FACTOR      PIC 9V99 COMP-3 VALUE 0.
           05  WS-SEX-FACTOR       PIC 9V99 COMP-3 VALUE 0.
           05  WS-ANNUAL           PIC 9(6)V99 COMP-3 VALUE 0.
           05  WS-SIZE-ADJ         PIC S9(6)V99 COMP-3 VALUE 0.
           05  WS-RIDER-PREM       PIC 9(5)V99 COMP-3 VALUE 0.
           05  WS-NET-ANNUAL       PIC S9(7)V99 COMP-3 VALUE 0.
           05  WS-MODAL-EXACT      PIC 9(7)V99 COMP-3 VALUE 0.
           05  WS-MODAL-DUE        PIC 9(7) VALUE 0.
           05  WS-INSTALMENTS      PIC 99 VALUE 0.
           05  WS-YEAR-COST        PIC 9(8) VALUE 0.
       01  WS-TALLY.
           05  WS-ACCEPT-CNT       PIC 9(3) VALUE 0.
           05  WS-DECLINE-CNT      PIC 9(3) VALUE 0.
           05  WS-REFER-CNT        PIC 9(3) VALUE 0.
           05  WS-INVALID-CNT      PIC 9(3) VALUE 0.
           05  WS-TOTAL-DUE        PIC 9(8) VALUE 0.
       01  WS-PRINT.
           05  PR-COVER            PIC ZZZ,ZZZ,ZZ9.
           05  PR-RATE             PIC Z9.999.
           05  PR-ANNUAL           PIC ZZZ,ZZ9.99.
           05  PR-ADJ              PIC +ZZZ,ZZ9.99.
           05  PR-NET              PIC $$,$$$,$$9.99.
           05  PR-DUE              PIC *,***,**9.
           05  PR-YEAR             PIC ZZ,ZZZ,ZZ9.
           05  PR-CNT              PIC ZZ9.
       PROCEDURE DIVISION.
       MAIN-CONTROL.
           PERFORM UNTIL WS-DONE OR WS-LINES >= 150
               MOVE SPACES TO APP-LINE
               ACCEPT APP-LINE
               IF APP-LINE = SPACES OR APP-POLICY = "*END"
                   SET WS-DONE TO TRUE
               ELSE
                   ADD 1 TO WS-LINES
                   PERFORM RATE-APPLICATION
               END-IF
           END-PERFORM
           PERFORM PRINT-SUMMARY
           IF WS-INVALID-CNT > 0
               MOVE 8 TO RETURN-CODE
           ELSE
               IF WS-REFER-CNT > 0
                   MOVE 4 TO RETURN-CODE
               END-IF
           END-IF
           STOP RUN.

       RATE-APPLICATION.
           MOVE SPACE TO WS-RESULT
           PERFORM EDIT-APPLICATION
           IF NOT APP-INVALID
               PERFORM FIND-BASE-RATE
           END-IF
           IF WS-RESULT = SPACE
               PERFORM COMPUTE-PREMIUM
           END-IF
           EVALUATE TRUE
               WHEN APP-ACCEPTED
                   ADD 1 TO WS-ACCEPT-CNT
                   PERFORM PRINT-QUOTE
               WHEN APP-DECLINED
                   ADD 1 TO WS-DECLINE-CNT
                   DISPLAY APP-POLICY " DECLINED - OUTSIDE AGE LIMITS"
               WHEN APP-REFERRED
                   ADD 1 TO WS-REFER-CNT
                   DISPLAY APP-POLICY " REFERRED TO UNDERWRITER"
               WHEN OTHER
                   ADD 1 TO WS-INVALID-CNT
           END-EVALUATE.

       EDIT-APPLICATION.
           IF APP-AGE-X NOT NUMERIC
               DISPLAY APP-POLICY " INVALID AGE [" APP-AGE-X "]"
               SET APP-INVALID TO TRUE
           END-IF
           IF NOT SEX-MALE AND NOT SEX-FEMALE
               DISPLAY APP-POLICY " INVALID SEX CODE"
               SET APP-INVALID TO TRUE
           END-IF
           IF NOT SMOKER-VALID
               DISPLAY APP-POLICY " INVALID SMOKER CODE"
               SET APP-INVALID TO TRUE
           END-IF
           IF APP-COVER-X NOT NUMERIC
               DISPLAY APP-POLICY " INVALID SUM ASSURED"
               SET APP-INVALID TO TRUE
           ELSE
               MOVE APP-COVER-X TO WS-COVER
               IF WS-COVER < 1000000 OR WS-COVER > 300000000
                   DISPLAY APP-POLICY " SUM ASSURED OUT OF RANGE"
                   SET APP-INVALID TO TRUE
               END-IF
           END-IF
           IF NOT (MODE-ANNUAL OR MODE-SEMI OR MODE-MONTHLY)
               DISPLAY APP-POLICY " INVALID PAYMENT MODE"
               SET APP-INVALID TO TRUE
           END-IF
           IF APP-RIDERS-X = SPACE
               MOVE 0 TO WS-RIDERS
           ELSE
               IF APP-RIDERS-X NUMERIC
                   MOVE APP-RIDERS-X TO WS-RIDERS
               ELSE
                   DISPLAY APP-POLICY " INVALID RIDER COUNT"
                   SET APP-INVALID TO TRUE
               END-IF
           END-IF
           IF NOT APP-INVALID
               MOVE APP-AGE-X TO WS-AGE
           END-IF.

       FIND-BASE-RATE.
           EVALUATE WS-AGE ALSO APP-SMOKER
               WHEN 18 THRU 29 ALSO "N"
                   MOVE 1.125 TO WS-RATE
               WHEN 18 THRU 29 ALSO "Y"
                   MOVE 1.840 TO WS-RATE
               WHEN 30 THRU 44 ALSO "N"
                   MOVE 2.375 TO WS-RATE
               WHEN 30 THRU 44 ALSO "Y"
                   MOVE 4.115 TO WS-RATE
               WHEN 45 THRU 59 ALSO "N"
                   MOVE 6.905 TO WS-RATE
               WHEN 45 THRU 59 ALSO "Y"
                   MOVE 12.640 TO WS-RATE
               WHEN 60 THRU 70 ALSO "N"
                   MOVE 19.775 TO WS-RATE
               WHEN 60 THRU 64 ALSO "Y"
                   MOVE 38.255 TO WS-RATE
               WHEN 65 THRU 70 ALSO "Y"
                   SET APP-REFERRED TO TRUE
               WHEN OTHER
                   SET APP-DECLINED TO TRUE
           END-EVALUATE
           EVALUATE APP-PLAN
               WHEN "T1"
                   MOVE 1.00 TO WS-PLAN-FACTOR
               WHEN "T2"
                   MOVE 1.35 TO WS-PLAN-FACTOR
               WHEN "W1"
                   MOVE 2.85 TO WS-PLAN-FACTOR
               WHEN "E1"
                   MOVE 4.60 TO WS-PLAN-FACTOR
                   IF WS-AGE > 55 AND NOT APP-DECLINED
                       SET APP-REFERRED TO TRUE
                   END-IF
               WHEN OTHER
                   DISPLAY APP-POLICY " UNKNOWN PLAN " APP-PLAN
                   SET APP-INVALID TO TRUE
           END-EVALUATE
           IF SEX-FEMALE
               MOVE 0.92 TO WS-SEX-FACTOR
           ELSE
               MOVE 1.00 TO WS-SEX-FACTOR
           END-IF.

       COMPUTE-PREMIUM.
      *    COVER IS RATED IN COMPLETE THOUSANDS ONLY
           COMPUTE WS-UNITS = WS-COVER / 1000
           COMPUTE WS-ANNUAL ROUNDED =
               WS-UNITS * WS-RATE * WS-PLAN-FACTOR * WS-SEX-FACTOR
               ON SIZE ERROR
                   SET APP-REFERRED TO TRUE
           END-COMPUTE
           IF APP-REFERRED
               EXIT PARAGRAPH
           END-IF
           EVALUATE TRUE
               WHEN WS-COVER >= 100000000
                   COMPUTE WS-SIZE-ADJ ROUNDED = WS-ANNUAL * -0.075
               WHEN WS-COVER >= 30000000
                   COMPUTE WS-SIZE-ADJ ROUNDED = WS-ANNUAL * -0.03
               WHEN WS-COVER < 3000000
                   COMPUTE WS-SIZE-ADJ ROUNDED = WS-ANNUAL * 0.045
               WHEN OTHER
                   MOVE ZERO TO WS-SIZE-ADJ
           END-EVALUATE
           COMPUTE WS-RIDER-PREM = WS-RIDERS * 1250.50
           COMPUTE WS-NET-ANNUAL =
               WS-ANNUAL + WS-SIZE-ADJ + WS-RIDER-PREM + 600
           EVALUATE TRUE
               WHEN MODE-ANNUAL
                   MOVE WS-NET-ANNUAL TO WS-MODAL-EXACT
                   MOVE 1 TO WS-INSTALMENTS
               WHEN MODE-SEMI
                   COMPUTE WS-MODAL-EXACT ROUNDED =
                       WS-NET-ANNUAL * 0.515
                   MOVE 2 TO WS-INSTALMENTS
               WHEN MODE-MONTHLY
                   COMPUTE WS-MODAL-EXACT ROUNDED =
                       WS-NET-ANNUAL * 0.0875
                   MOVE 12 TO WS-INSTALMENTS
           END-EVALUATE
      *    THE INSTALMENT ACTUALLY COLLECTED DROPS THE FRACTION
           MOVE WS-MODAL-EXACT TO WS-MODAL-DUE
           MULTIPLY WS-MODAL-DUE BY WS-INSTALMENTS
               GIVING WS-YEAR-COST
           ADD WS-MODAL-DUE TO WS-TOTAL-DUE
           SET APP-ACCEPTED TO TRUE.

       PRINT-QUOTE.
           MOVE WS-COVER TO PR-COVER
           MOVE WS-RATE TO PR-RATE
           DISPLAY APP-POLICY " AGE " WS-AGE " " APP-SEX APP-SMOKER
               " PLAN " APP-PLAN " COVER " PR-COVER " RATE " PR-RATE
           MOVE WS-ANNUAL TO PR-ANNUAL
           MOVE WS-SIZE-ADJ TO PR-ADJ
           DISPLAY "   BASE ANNUAL " PR-ANNUAL "  SIZE ADJ " PR-ADJ
               "  RIDERS " WS-RIDERS
           MOVE WS-NET-ANNUAL TO PR-NET
           MOVE WS-MODAL-DUE TO PR-DUE
           MOVE WS-YEAR-COST TO PR-YEAR
           DISPLAY "   NET ANNUAL " PR-NET "  MODE " APP-MODE
               " DUE " PR-DUE " X " WS-INSTALMENTS " = " PR-YEAR.

       PRINT-SUMMARY.
           DISPLAY "=== RATING SUMMARY ==="
           MOVE WS-ACCEPT-CNT TO PR-CNT
           DISPLAY "ACCEPTED " PR-CNT
           MOVE WS-DECLINE-CNT TO PR-CNT
           DISPLAY "DECLINED " PR-CNT
           MOVE WS-REFER-CNT TO PR-CNT
           DISPLAY "REFERRED " PR-CNT
           MOVE WS-INVALID-CNT TO PR-CNT
           DISPLAY "INVALID  " PR-CNT
           MOVE WS-TOTAL-DUE TO PR-YEAR
           DISPLAY "FIRST INSTALMENTS DUE " PR-YEAR.
