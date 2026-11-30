      * FILESUM - sales file summary (toride difftest sample, MIT).
      * stdin : one line, the "large amount" limit, PIC 9(5).
      * input : SALES.DAT (LINE SEQUENTIAL), output: REPORT.DAT + stdout.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. FILESUM.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT SALES-FILE ASSIGN TO "SALES.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FS.
           SELECT REPORT-FILE ASSIGN TO "REPORT.DAT"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  SALES-FILE.
       01  SALES-REC.
           05  S-ID           PIC X(5).
           05  S-NAME         PIC X(10).
           05  S-KIND         PIC X.
               88  S-CREDIT   VALUE "C".
               88  S-DEBIT    VALUE "D".
           05  S-AMOUNT       PIC S9(5)V99 SIGN LEADING SEPARATE.
       FD  REPORT-FILE.
       01  REPORT-REC         PIC X(40).
       WORKING-STORAGE SECTION.
       01  WS-FS              PIC XX.
       01  WS-PARM.
           05  WS-LIMIT       PIC 9(5).
       01  WS-EOF             PIC X VALUE "N".
       01  WS-COUNT           PIC 9(5) VALUE 0.
       01  WS-BIG             PIC 9(5) VALUE 0.
       01  WS-TOTAL           PIC S9(7)V99 VALUE 0.
       01  WS-AVG             PIC S9(7)V9 VALUE 0.
       01  OUT-LINE.
           05  O-ID           PIC X(5).
           05  FILLER         PIC X VALUE SPACE.
           05  O-NAME         PIC X(8).
           05  FILLER         PIC X VALUE SPACE.
           05  O-AMT          PIC -(5)9.99.
           05  FILLER         PIC X VALUE SPACE.
           05  O-FLAG         PIC X.
       01  D-TOTAL            PIC -(7)9.99.
       01  D-AVG              PIC -(7)9.9.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-PARM
           IF WS-LIMIT IS NOT NUMERIC
               MOVE 1000 TO WS-LIMIT
           END-IF
           OPEN INPUT SALES-FILE
           IF WS-FS NOT = "00"
               DISPLAY "NO INPUT FILE"
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           OPEN OUTPUT REPORT-FILE
           PERFORM UNTIL WS-EOF = "Y"
               READ SALES-FILE
                   AT END
                       MOVE "Y" TO WS-EOF
                   NOT AT END
                       PERFORM PROCESS-REC
               END-READ
           END-PERFORM
           CLOSE SALES-FILE
           CLOSE REPORT-FILE
           IF WS-COUNT > 0
               DIVIDE WS-TOTAL BY WS-COUNT GIVING WS-AVG ROUNDED
           END-IF
           MOVE WS-TOTAL TO D-TOTAL
           MOVE WS-AVG TO D-AVG
           DISPLAY "COUNT " WS-COUNT " TOTAL " D-TOTAL " AVG " D-AVG
               " BIG " WS-BIG
           STOP RUN.
       PROCESS-REC.
           IF S-AMOUNT IS NOT NUMERIC
               DISPLAY "BAD " S-ID
           ELSE
               EVALUATE TRUE
                   WHEN S-CREDIT
                       ADD S-AMOUNT TO WS-TOTAL
                       PERFORM WRITE-LINE
                   WHEN S-DEBIT
                       SUBTRACT S-AMOUNT FROM WS-TOTAL
                       PERFORM WRITE-LINE
                   WHEN OTHER
                       DISPLAY "KIND? " S-ID
               END-EVALUATE
           END-IF.
       WRITE-LINE.
           ADD 1 TO WS-COUNT
           MOVE S-ID TO O-ID
           MOVE S-NAME TO O-NAME
           MOVE S-AMOUNT TO O-AMT
           IF S-AMOUNT > WS-LIMIT
               MOVE "*" TO O-FLAG
               ADD 1 TO WS-BIG
           ELSE
               MOVE SPACE TO O-FLAG
           END-IF
           WRITE REPORT-REC FROM OUT-LINE.
