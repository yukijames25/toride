       IDENTIFICATION DIVISION.
       PROGRAM-ID. TINY.
      * Test fixture for the migrate pipeline: one input line per
      * record, classified by its first byte, until END or a blank line
      * (GnuCOBOL's ACCEPT yields spaces at end of input).
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINE            PIC X(12).
       01  WS-COUNT           PIC 9(3) VALUE 0.
       01  WS-EOF             PIC X VALUE "N".
           88  AT-EOF         VALUE "Y".
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM UNTIL AT-EOF
               ACCEPT WS-LINE
               IF WS-LINE(1:3) = "END" OR WS-LINE = SPACES
                   MOVE "Y" TO WS-EOF
               ELSE
                   ADD 1 TO WS-COUNT
                   IF WS-LINE(1:1) = "A"
                       DISPLAY "ALPHA:" WS-LINE
                   ELSE
                       DISPLAY "OTHER:" WS-LINE
                   END-IF
               END-IF
           END-PERFORM
           DISPLAY "COUNT=" WS-COUNT
           STOP RUN.
