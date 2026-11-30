       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL.
      * Clean original: fixed file name, checked subscript, SIZE ERROR.
      * A comment that mentions CALL "SYSTEM" USING WS-EMP-ID must
      * not be reported.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT RATE-FILE ASSIGN TO "RATES.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FS.
       DATA DIVISION.
       FILE SECTION.
       FD  RATE-FILE.
       01  RATE-REC.
           05  RATE-GRADE          PIC 9.
           05  RATE-VALUE          PIC 9(3)V99.
       WORKING-STORAGE SECTION.
       01  WS-FS                   PIC XX.
       01  WS-EMP-ID               PIC X(8).
       01  WS-GRADE                PIC 9.
       01  WS-HOURS                PIC 9(3)V9.
       01  WS-PAY                  PIC 9(7)V99.
       01  WS-PAY-OUT              PIC Z,ZZZ,ZZ9.99.
       01  WS-RATE-TABLE.
           05  WS-RATE             PIC 9(3)V99 OCCURS 9 TIMES.
       01  WS-EOF                  PIC X VALUE "N".
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-EMP-ID.
           ACCEPT WS-GRADE.
           ACCEPT WS-HOURS.
           OPEN INPUT RATE-FILE.
           PERFORM UNTIL WS-EOF = "Y"
               READ RATE-FILE
                   AT END MOVE "Y" TO WS-EOF
                   NOT AT END
                       IF RATE-GRADE >= 1 AND RATE-GRADE <= 9
                           MOVE RATE-VALUE TO WS-RATE(RATE-GRADE)
                       END-IF
               END-READ
           END-PERFORM.
           CLOSE RATE-FILE.
           IF WS-GRADE < 1 OR WS-GRADE > 9
               DISPLAY "BAD GRADE"
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF.
           COMPUTE WS-PAY ROUNDED = WS-HOURS * WS-RATE(WS-GRADE)
               ON SIZE ERROR
                   DISPLAY "PAY OVERFLOW"
                   MOVE 9 TO RETURN-CODE
                   STOP RUN
           END-COMPUTE.
           MOVE WS-PAY TO WS-PAY-OUT.
           DISPLAY "EMP " WS-EMP-ID " PAY " WS-PAY-OUT.
           STOP RUN.
