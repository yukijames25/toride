       IDENTIFICATION DIVISION.
       PROGRAM-ID. FILES.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT IN-FILE ASSIGN TO "INPUT.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-IN-STATUS.
           SELECT OPTIONAL OUT-FILE ASSIGN "OUTPUT.DAT"
               ORGANIZATION LINE SEQUENTIAL
               ACCESS MODE IS SEQUENTIAL
               STATUS WS-OUT-STATUS.
           SELECT LOG-FILE ASSIGN TO "LOG.DAT"
               LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  IN-FILE.
       01  IN-REC.
           05  IN-ID          PIC 9(4).
           05  IN-NAME        PIC X(10).
           05  IN-AMOUNT      PIC S9(5)V99.
       01  IN-ALT.
           05  IN-TYPE        PIC X.
           05  IN-REST        PIC X(29).
       FD  OUT-FILE
           RECORD CONTAINS 40 CHARACTERS
           LABEL RECORDS ARE STANDARD.
       01  OUT-REC            PIC X(40).
       FD  LOG-FILE.
       01  LOG-REC.
           05  LOG-TEXT       PIC X(20).
       WORKING-STORAGE SECTION.
       01  WS-IN-STATUS       PIC XX.
       01  WS-OUT-STATUS      PIC XX.
       01  WS-EOF             PIC X VALUE "N".
           88  AT-EOF             VALUE "Y".
       01  WS-COUNT           PIC 9(4) VALUE 0.
       01  WS-TOTAL           PIC S9(7)V99 VALUE 0.
       01  WS-COPY.
           05  WC-ID          PIC 9(4).
           05  WC-NAME        PIC X(10).
           05  WC-AMOUNT      PIC S9(5)V99.
       01  WS-LINE.
           05  WL-NAME        PIC X(10).
           05  FILLER         PIC X VALUE SPACE.
           05  WL-AMOUNT      PIC ZZ,ZZ9.99-.
       01  WS-ANSWER          PIC X(8).
       01  WS-NUM-IN          PIC 9(3).
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-ANSWER.
           ACCEPT WS-NUM-IN FROM CONSOLE
           END-ACCEPT.
           OPEN INPUT IN-FILE
                OUTPUT OUT-FILE LOG-FILE.
           IF WS-IN-STATUS NOT = "00"
               DISPLAY "CANNOT OPEN " WS-IN-STATUS
               MOVE 8 TO RETURN-CODE
               STOP RUN.
           PERFORM UNTIL AT-EOF
               READ IN-FILE
                   AT END
                       SET AT-EOF TO TRUE
                   NOT AT END
                       ADD 1 TO WS-COUNT
                       PERFORM PROCESS-REC
               END-READ
           END-PERFORM.
           CLOSE IN-FILE.
           OPEN INPUT IN-FILE.
           READ IN-FILE INTO WS-COPY
               AT END DISPLAY "EMPTY".
           READ IN-FILE NEXT RECORD AT END CONTINUE.
           READ IN-FILE RECORD INTO WS-COPY
               NOT AT END DISPLAY WC-NAME
           END-READ.
           READ IN-FILE.
           CLOSE IN-FILE OUT-FILE.
           OPEN EXTEND OUT-FILE.
           MOVE "TRAILER" TO OUT-REC.
           WRITE OUT-REC.
           WRITE OUT-REC FROM "LITERAL LINE".
           WRITE LOG-REC FROM WS-ANSWER
           END-WRITE.
           CLOSE OUT-FILE
                 LOG-FILE.
           DISPLAY WS-COUNT " " WS-TOTAL " " WS-NUM-IN.
           STOP RUN.
       PROCESS-REC.
           IF IN-TYPE = "#"
               EXIT PARAGRAPH.
           ADD IN-AMOUNT TO WS-TOTAL.
           MOVE IN-NAME TO WL-NAME.
           MOVE IN-AMOUNT TO WL-AMOUNT.
           WRITE OUT-REC FROM WS-LINE.
