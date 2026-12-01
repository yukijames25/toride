       IDENTIFICATION DIVISION.
       PROGRAM-ID. MUTNUM.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  IN-REC.
           05  IN-A          PIC 9(4).
           05  IN-B          PIC 9(4).
       01  WS-R              PIC 9(3)V9.
       01  WS-T              PIC 9(3)V9.
       01  WS-S              PIC S9(4).
       01  WS-U              PIC 9(3).
       01  WS-V              PIC 9(4).
       01  WS-Q              PIC 9(4).
       01  WS-SUM            PIC 9(3) VALUE 0.
       01  WS-CNT            PIC 9(2) VALUE ZERO.
       01  WS-I              PIC 9(2).
       01  WS-GRADE          PIC 9(4).
           88  G-LOW         VALUE 0 THRU 49.
           88  G-HIGH        VALUE 50 THRU 9999.
       01  ED-A              PIC ZZ,ZZ9.
       PROCEDURE DIVISION.
       MAIN.
           ACCEPT IN-REC
           COMPUTE WS-R ROUNDED = IN-A / 8
           COMPUTE WS-T = IN-A / 8
           DISPLAY WS-R " " WS-T
           COMPUTE WS-U = IN-A * 3
               ON SIZE ERROR DISPLAY "OVERFLOW"
           END-COMPUTE
           ADD IN-A TO WS-SUM
           DISPLAY WS-U " " WS-SUM
           SUBTRACT IN-B FROM IN-A GIVING WS-S
           DISPLAY WS-S
           MOVE WS-S TO WS-V
           DISPLAY WS-V
           COMPUTE WS-Q = IN-A / 4 * 4
           DISPLAY WS-Q
           MOVE IN-A TO WS-GRADE
           IF G-LOW
               DISPLAY "LOW"
           END-IF
           IF G-HIGH
               DISPLAY "HIGH"
           END-IF
           EVALUATE IN-B
               WHEN 1 THRU 10
                   DISPLAY "SMALL"
               WHEN OTHER
                   DISPLAY "OTHER"
           END-EVALUATE
           IF IN-B > 10
               DISPLAY "BIG"
           END-IF
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 3
               ADD 1 TO WS-CNT
           END-PERFORM
           PERFORM 2 TIMES
               ADD 10 TO WS-CNT
           END-PERFORM
           DISPLAY WS-CNT
           MOVE IN-A TO ED-A
           DISPLAY ED-A
           STOP RUN.
