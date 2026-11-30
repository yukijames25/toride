       IDENTIFICATION DIVISION.
       PROGRAM-ID. CONTROL.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  A              PIC 9(3) VALUE 1.
       01  B              PIC 9(3) VALUE 2.
       01  C              PIC 9(3) VALUE 3.
       01  S              PIC S9(3) VALUE -5.
       01  X              PIC X(5) VALUE "HELLO".
       01  Y              PIC X(5) VALUE "12345".
       01  I              PIC 9(3) VALUE 0.
       01  J              PIC 9(3) VALUE 0.
       01  K              PIC 9(3) VALUE 0.
       01  N              PIC 9(3) VALUE 3.
       01  FLAGS.
           05  F-EOF      PIC X VALUE "N".
               88  EOF-YES    VALUE "Y".
               88  EOF-NO     VALUE "N".
           05  F-KIND     PIC 9 VALUE 2.
               88  KIND-LOW   VALUE 1 THRU 3.
               88  KIND-HIGH  VALUE 7 8 9.
       PROCEDURE DIVISION.
       MAIN-SECTION SECTION.
       MAIN-PARA.
           PERFORM IF-TESTS.
           PERFORM EVAL-TESTS.
           PERFORM PERFORM-TESTS.
           PERFORM SUB-SECTION.
           PERFORM STEP-1 THRU STEP-3.
           PERFORM STEP-1 THROUGH STEP-2 2 TIMES.
           GO TO FINISH.
       IF-TESTS.
           IF A = 1 DISPLAY "A1".
           IF A = 1 THEN DISPLAY "T" ELSE DISPLAY "F" END-IF.
           IF A > B
               DISPLAY "GT"
           ELSE
               IF B > C
                   DISPLAY "B>C"
               ELSE
                   IF C = 3
                       DISPLAY "C3"
                   ELSE
                       DISPLAY "NONE".
           IF A NOT = B AND B NOT > C AND C NOT < A
               DISPLAY "NOTS".
           IF A IS EQUAL TO 1 AND B IS GREATER THAN A
                   AND A IS LESS THAN B AND B EQUALS 2
               DISPLAY "WORDS".
           IF A GREATER THAN OR EQUAL TO 1 AND
              B LESS THAN OR EQUAL TO 2 AND A >= 1 AND B <= 2
              AND A <> B
               DISPLAY "GE-LE".
           IF A IS NOT GREATER THAN B AND A NOT LESS THAN 1
              AND A IS NOT EQUAL TO B
               DISPLAY "NOT-WORDS".
           IF Y IS NUMERIC AND X IS NOT NUMERIC AND X ALPHABETIC
              AND X IS ALPHABETIC-UPPER AND X NOT ALPHABETIC-LOWER
               DISPLAY "CLASS".
           IF S IS NEGATIVE AND A IS POSITIVE AND I IS ZERO
              AND A IS NOT ZERO AND S NOT POSITIVE
               DISPLAY "SIGN".
           IF EOF-NO AND NOT EOF-YES AND (KIND-LOW OR KIND-HIGH)
               DISPLAY "88".
           IF A = 1 OR 2 OR 3 DISPLAY "ABBR1".
           IF A = 2 OR > 0 AND < 5 DISPLAY "ABBR2".
           IF A NOT = 2 AND 3 DISPLAY "ABBR3".
           IF A = 1 AND NOT B DISPLAY "ABBR4".
           IF NOT (A = 2 OR B = 3) AND NOT A > B DISPLAY "PAREN".
           IF (A + B) * 2 = C * 2 OR A + B < C - 1
               DISPLAY "EXPR".
           IF X (1:1) = "H" AND X (2:) NOT = SPACES AND A = ZERO + 1
               DISPLAY "REFMOD".
           IF A = 9
               NEXT SENTENCE
           ELSE
               DISPLAY "NOT 9".
           IF A = 1
               CONTINUE
           ELSE
               NEXT SENTENCE
           END-IF
           DISPLAY "AFTER CONTINUE".
       EVAL-TESTS.
           EVALUATE A
               WHEN 1 DISPLAY "ONE"
               WHEN 2
               WHEN 3 DISPLAY "TWO-THREE"
               WHEN 4 THRU 6 DISPLAY "4-6"
               WHEN NOT 7 DISPLAY "NOT 7"
               WHEN OTHER DISPLAY "OTHER"
           END-EVALUATE.
           EVALUATE TRUE
               WHEN A > B DISPLAY "A>B"
               WHEN EOF-YES DISPLAY "EOF"
               WHEN A = 1 AND B = 2 DISPLAY "BOTH"
               WHEN OTHER CONTINUE
           END-EVALUATE.
           EVALUATE A ALSO B ALSO TRUE
               WHEN 1 ALSO 1 THROUGH 3 ALSO C = 3 DISPLAY "ALSO-1"
               WHEN 2 ALSO ANY ALSO ANY
               WHEN ANY ALSO 9 ALSO EOF-YES DISPLAY "ALSO-2"
               WHEN OTHER DISPLAY "ALSO-OTHER"
           END-EVALUATE.
           EVALUATE A + B
               WHEN C DISPLAY "SUM"
               WHEN C + 1 THRU C + 5 DISPLAY "SUM+"
           END-EVALUATE.
           EVALUATE X ALSO A > B
               WHEN "HELLO" ALSO FALSE DISPLAY "STR-FALSE"
               WHEN SPACES ALSO TRUE DISPLAY "SPACE-TRUE"
           END-EVALUATE.
           EVALUATE FALSE
               WHEN EOF-YES DISPLAY "NOT EOF"
           END-EVALUATE.
           EVALUATE TRUE
               WHEN KIND-LOW
                   IF A = 1 DISPLAY "NESTED" END-IF
                   EVALUATE B WHEN 2 DISPLAY "INNER" END-EVALUATE
               WHEN OTHER DISPLAY "X".
       PERFORM-TESTS.
           PERFORM STEP-1.
           PERFORM STEP-1 3 TIMES.
           PERFORM STEP-1 N TIMES.
           MOVE 0 TO I.
           PERFORM STEP-2 UNTIL I >= 3.
           MOVE 0 TO I.
           PERFORM STEP-2 WITH TEST AFTER UNTIL I >= 3.
           PERFORM STEP-2 TEST BEFORE UNTIL I >= 6.
           PERFORM STEP-3 VARYING I FROM 1 BY 1 UNTIL I > 3.
           PERFORM STEP-3 WITH TEST AFTER
               VARYING I FROM 10 BY -2 UNTIL I < 5.
           PERFORM STEP-3 VARYING I FROM 1 BY 1 UNTIL I > 2
               AFTER J FROM 1 BY 1 UNTIL J > 2.
           PERFORM 2 TIMES DISPLAY "INLINE" END-PERFORM.
           PERFORM N TIMES
               ADD 1 TO K
           END-PERFORM.
           PERFORM UNTIL K > 10
               ADD 3 TO K
           END-PERFORM.
           PERFORM WITH TEST AFTER UNTIL K > 10
               ADD 1 TO K
           END-PERFORM.
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 5
               IF I = 2 EXIT PERFORM CYCLE END-IF
               IF I = 4 EXIT PERFORM END-IF
               DISPLAY "I=" I
           END-PERFORM.
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 2
                   AFTER J FROM 1 BY 1 UNTIL J > 2
               PERFORM VARYING K FROM 3 BY -1 UNTIL K = 0
                   DISPLAY I J K
               END-PERFORM
           END-PERFORM.
           PERFORM EXIT-TESTS.
       EXIT-TESTS.
           IF A = 1 EXIT PARAGRAPH.
           DISPLAY "NOT REACHED".
       STEP-1.
           DISPLAY "STEP-1".
       STEP-2.
           ADD 1 TO I.
           DISPLAY "STEP-2 " I.
       STEP-3.
           DISPLAY "STEP-3 " I " " J.
       STEP-EXIT.
           EXIT.
       SUB-SECTION SECTION.
       SUB-1.
           DISPLAY "SUB-1".
           IF A = 1 EXIT SECTION.
           DISPLAY "NOT REACHED".
       SUB-2.
           DISPLAY "NOT REACHED EITHER".
       END-SECTION SECTION.
       FINISH.
           DISPLAY "DONE".
           MOVE 3 TO RETURN-CODE.
           STOP RUN.
