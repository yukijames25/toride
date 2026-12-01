       IDENTIFICATION DIVISION.
       PROGRAM-ID. MUTSTR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  IN-LINE           PIC X(20).
       01  WS-NAME           PIC X(8).
       01  WS-SHORT          PIC X(4).
       01  WS-JR             PIC X(6) JUSTIFIED RIGHT.
       01  WS-OUT            PIC X(30).
       01  WS-CNT            PIC 9(2) VALUE 0.
       01  WS-P1             PIC X(10).
       01  WS-P2             PIC X(10).
       PROCEDURE DIVISION.
       MAIN.
           ACCEPT IN-LINE
           MOVE IN-LINE(1:8) TO WS-NAME
           MOVE WS-NAME TO WS-SHORT
           MOVE WS-SHORT TO WS-JR
           DISPLAY "[" WS-NAME "][" WS-SHORT "][" WS-JR "]"
           IF IN-LINE(3:2) = "CD"
               DISPLAY "HIT"
           END-IF
           MOVE SPACES TO WS-OUT
           STRING WS-NAME DELIMITED BY SIZE
                  "|" DELIMITED BY SIZE
                  WS-SHORT DELIMITED BY SPACE
                  INTO WS-OUT
           DISPLAY "[" WS-OUT "]"
           INSPECT IN-LINE TALLYING WS-CNT FOR ALL "A"
           DISPLAY WS-CNT
           MOVE SPACES TO WS-P1 WS-P2
           UNSTRING IN-LINE DELIMITED BY ","
               INTO WS-P1 WS-P2
           DISPLAY "[" WS-P1 "][" WS-P2 "]"
           STOP RUN.
