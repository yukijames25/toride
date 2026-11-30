       IDENTIFICATION DIVISION.
       PROGRAM-ID. USESCALL.
      * Test fixture: CALL is outside the rule-based translator's subset.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-ARG             PIC X(8) VALUE "HELLO".
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "BEFORE"
           CALL "SUBPROG" USING WS-ARG
           DISPLAY "AFTER"
           STOP RUN.
