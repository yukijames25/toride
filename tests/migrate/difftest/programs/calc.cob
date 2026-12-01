      * CALC - order line calculator (toride difftest sample, MIT).
      * stdin: one fixed-layout line per order, ended by "END" or a
      * blank line (ACCEPT yields spaces/zero-length at end of input).
       IDENTIFICATION DIVISION.
       PROGRAM-ID. CALC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  IN-REC.
           05  IN-CODE        PIC X(3).
               88  IS-END     VALUE "END".
           05  IN-QTY         PIC 9(3).
           05  IN-PRICE       PIC 9(5)V99.
           05  IN-RATE        PIC 9V999.
       01  WS-AMOUNT          PIC 9(7)V99.
       01  WS-TAX             PIC 9(7)V99.
       01  WS-FEE             PIC 9(3).
       01  WS-TOTAL           PIC 9(9)V99 VALUE 0.
       01  WS-COUNT           PIC 9(4) VALUE 0.
       01  WS-ERRORS          PIC 9(4) VALUE 0.
       01  WS-LINES           PIC 9(4) VALUE 0.
       01  OUT-AMT            PIC Z(6)9.99.
       01  OUT-TAX            PIC Z(6)9.99.
       01  OUT-TOTAL          PIC Z(8)9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM READ-LINE
           PERFORM UNTIL IS-END OR IN-REC = SPACES
                   OR WS-LINES >= 2000
               PERFORM PROCESS-LINE
               PERFORM READ-LINE
           END-PERFORM
           MOVE WS-TOTAL TO OUT-TOTAL
           DISPLAY "TOTAL " OUT-TOTAL " COUNT " WS-COUNT
               " ERRORS " WS-ERRORS
           IF WS-ERRORS > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       READ-LINE.
           MOVE SPACES TO IN-REC
           ACCEPT IN-REC
           ADD 1 TO WS-LINES.
       PROCESS-LINE.
           IF IN-QTY IS NOT NUMERIC OR IN-PRICE IS NOT NUMERIC
                   OR IN-RATE IS NOT NUMERIC
               ADD 1 TO WS-ERRORS
               DISPLAY "ERR " IN-CODE
           ELSE
               PERFORM CALC-LINE
           END-IF.
       CALC-LINE.
           COMPUTE WS-AMOUNT = IN-QTY * IN-PRICE
           COMPUTE WS-TAX ROUNDED = WS-AMOUNT * IN-RATE
           EVALUATE TRUE
               WHEN WS-AMOUNT >= 10000
                   MOVE 0 TO WS-FEE
               WHEN WS-AMOUNT >= 1000
                   MOVE 50 TO WS-FEE
               WHEN OTHER
                   MOVE 100 TO WS-FEE
           END-EVALUATE
           MOVE WS-AMOUNT TO OUT-AMT
           MOVE WS-TAX TO OUT-TAX
           EVALUATE IN-CODE
               WHEN "ADD"
                   ADD WS-AMOUNT WS-TAX TO WS-TOTAL
                   ADD 1 TO WS-COUNT
                   DISPLAY "ADD " OUT-AMT " " OUT-TAX " " WS-FEE
               WHEN "SUB"
                   IF WS-AMOUNT > WS-TOTAL
                       DISPLAY "SUB UNDERFLOW"
                       ADD 1 TO WS-ERRORS
                   ELSE
                       SUBTRACT WS-AMOUNT FROM WS-TOTAL
                       ADD 1 TO WS-COUNT
                       DISPLAY "SUB " OUT-AMT " " OUT-TAX " " WS-FEE
                   END-IF
               WHEN "RST"
                   MOVE 0 TO WS-TOTAL
                   DISPLAY "RST"
               WHEN OTHER
                   DISPLAY "UNKNOWN " IN-CODE
           END-EVALUATE.
