       IDENTIFICATION DIVISION.
       PROGRAM-ID. SEARCHT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  W-TABLE.
           05  W-ENTRY OCCURS 5 TIMES
                   ASCENDING KEY IS W-CODE
                   INDEXED BY IX IY.
               10  W-CODE     PIC 9(3).
               10  W-NAME     PIC X(5).
       01  W-KEY              PIC 9(3) VALUE 30.
       01  W-POS              PIC 9(3) VALUE 0.
       01  N                  PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM VARYING IX FROM 1 BY 1 UNTIL IX > 5
               SET N TO IX
               COMPUTE W-CODE (IX) = N * 10
               MOVE "NAME" TO W-NAME (IX)
           END-PERFORM.
           SET IX TO 1.
           SEARCH W-ENTRY
               AT END DISPLAY "NOT FOUND"
               WHEN W-CODE (IX) = W-KEY
                   DISPLAY "FOUND " W-NAME (IX)
               WHEN W-CODE (IX) > 40
                   DISPLAY "PAST"
           END-SEARCH.
           SET IX TO 1.
           SEARCH W-ENTRY VARYING W-POS
               WHEN W-CODE (IX) = 99 NEXT SENTENCE.
           SEARCH ALL W-ENTRY
               AT END DISPLAY "ALL NOT FOUND"
               WHEN W-CODE (IX) = W-KEY
                   DISPLAY "ALL FOUND"
           END-SEARCH.
           SET IX IY TO 3.
           SET IX UP BY 1.
           SET IY DOWN BY 2.
           SET W-POS TO IX.
           SET IX TO IY.
           IF IX = 1 AND IY < 2 DISPLAY "INDEX COMPARE".
           DISPLAY W-CODE (IX + 1) " " W-CODE (IY) " " W-POS.
           GOBACK.
