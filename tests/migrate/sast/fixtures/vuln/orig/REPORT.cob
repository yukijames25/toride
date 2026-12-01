       IDENTIFICATION DIVISION.
       PROGRAM-ID. REPORT1.
      * Vulnerable original (test fixture). The weaknesses are in the
      * COBOL already; a faithful migration carries them over.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT IN-FILE ASSIGN TO WS-FILE-NAME
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  IN-FILE.
       01  IN-REC                  PIC X(80).
       WORKING-STORAGE SECTION.
       01  WS-FILE-NAME            PIC X(40).
       01  WS-USER                 PIC X(20).
       01  WS-INPUT-PW             PIC X(20).
       01  WS-ADMIN-PASSWORD       PIC X(20)
                                   VALUE "EXAMPLE-NOT-A-SECRET".
       01  WS-COMMAND              PIC X(80).
       01  WS-EOF                  PIC X VALUE "N".
       PROCEDURE DIVISION.
       MAIN-PARA.
           ACCEPT WS-USER.
           ACCEPT WS-INPUT-PW.
           ACCEPT WS-FILE-NAME.
           IF WS-INPUT-PW NOT = WS-ADMIN-PASSWORD
               DISPLAY "DENIED " WS-ADMIN-PASSWORD
               MOVE 4 TO RETURN-CODE
               STOP RUN
           END-IF.
           STRING "echo " DELIMITED BY SIZE
                  WS-USER DELIMITED BY SPACE
                  INTO WS-COMMAND.
           CALL "SYSTEM" USING WS-COMMAND.
           OPEN INPUT IN-FILE.
           PERFORM UNTIL WS-EOF = "Y"
               READ IN-FILE
                   AT END MOVE "Y" TO WS-EOF
                   NOT AT END DISPLAY IN-REC
               END-READ
           END-PERFORM.
           CLOSE IN-FILE.
           STOP RUN.
