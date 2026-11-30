       IDENTIFICATION DIVISION.
       PROGRAM-ID. MISCPRB.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  TBL.
           05  ROW OCCURS 3 TIMES.
               10  RA PIC X(2).
               10  FILLER PIC X VALUE "-".
               10  RN PIC 9(2) OCCURS 2 TIMES.
               10  RP PIC S9(3) COMP-3.
               10  RE PIC ZZ9.
       01  G.
           05  GA PIC X(3) VALUE "abc".
           05  FILLER PIC X(2).
           05  GN PIC S9(3) SIGN LEADING SEPARATE.
           05  GB PIC S9(4) COMP VALUE -12.
           05  GR REDEFINES GB PIC XX.
       01  V1 PIC X(6) VALUE ALL "xy".
       01  V2 PIC 9(4) VALUE 12.
       01  V3 PIC S9(3)V99 VALUE -1.5.
       01  V4 PIC X(4) JUSTIFIED RIGHT VALUE "ab".
       01  V5 PIC ZZ9.99 VALUE "ab".
       01  V6 PIC X(3) VALUE HIGH-VALUES.
       01  I PIC 9.
       01  J PIC 9.
       01  K PIC S9(2) VALUE 0.
       01  D1 PIC 9(3) VALUE 12.
       01  D2 PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-SEC SECTION.
       M0.
           DISPLAY "[" TBL "]".
           DISPLAY "[" G "]" GN "|" GB "|" V1 "|" V2 "|" V3 "|" V4
               "|" V5 "|".
           IF V6 = HIGH-VALUES DISPLAY "HV".
           MOVE ALL "z" TO TBL
           INITIALIZE ROW (2)
           DISPLAY "[" TBL "]".
           INITIALIZE TBL G V5
           DISPLAY "[" TBL "]" "[" G "]" V5 "|".
           PERFORM P1 THRU P3
           DISPLAY "AFTER THRU " K
           PERFORM S2
           DISPLAY "AFTER S2 " K
           PERFORM P1
           DISPLAY "AFTER P1 " K
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 3
               AFTER J FROM 1 BY 1 UNTIL J > 2
               IF I = 2 AND J = 1 EXIT PERFORM CYCLE END-IF
               DISPLAY "IJ " I J
               IF I = 3 EXIT PERFORM END-IF
           END-PERFORM
           DISPLAY "END " I J
           PERFORM WITH TEST AFTER VARYING I FROM 1 BY 2 UNTIL I > 4
               DISPLAY "TA " I
           END-PERFORM
           PERFORM 3 TIMES ADD 1 TO K END-PERFORM
           PERFORM P1 2 TIMES
           DISPLAY "K " K
           IF K > 0 NEXT SENTENCE ELSE DISPLAY "NO" END-IF
           DISPLAY "SKIPPED".
           DISPLAY "NEXT".
           DIVIDE D1 BY D2 GIVING K
           DISPLAY "DIV0 " K
           DIVIDE D1 BY D2 GIVING K REMAINDER I
               ON SIZE ERROR DISPLAY "SE " K I
           END-DIVIDE
           COMPUTE K = D1 / D2 + 1
               ON SIZE ERROR DISPLAY "SE2 " K
           END-COMPUTE
           MOVE -5 TO K
           MOVE K TO D2
           DISPLAY D2 " " K
           COMPUTE K ROUNDED = -2.5
           DISPLAY K
           COMPUTE K ROUNDED = 2.5 * 3
           DISPLAY K
           COMPUTE K = 1000 / 7
           DISPLAY K
           COMPUTE K = -100
           DISPLAY K
           GO TO P4.
       P1.
           ADD 1 TO K.
       P2.
           ADD 10 TO K
           IF K > 30 GO TO P3.
           ADD 5 TO K.
       P3.
           ADD 1 TO K.
       S2 SECTION.
       S2A.
           ADD 1 TO K
           IF K > 0 EXIT SECTION.
           DISPLAY "NOT HERE".
       S2B.
           DISPLAY "NOT HERE EITHER".
       S3 SECTION.
       P4.
           DISPLAY "P4 " K
           PERFORM P5
           DISPLAY "UNREACHED".
       P5.
           MOVE 7 TO RETURN-CODE
           PERFORM P6.
       P6.
           DISPLAY "STOPPING" WITH NO ADVANCING
           STOP RUN.
