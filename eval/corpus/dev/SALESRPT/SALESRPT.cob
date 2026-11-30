       IDENTIFICATION DIVISION.
       PROGRAM-ID. SALESRPT.
      *****************************************************************
      * SALES REPORT WITH REGION CONTROL BREAKS AND CONTROL TOTALS.
      * SALES.DAT (EXPECTED IN REGION ORDER):
      *   COL 1-2   REGION
      *   COL 3-8   SALES REP
      *   COL 9     SIGN (+, - OR BLANK)
      *   COL 10-17 AMOUNT 9(6)V99 (LEADING SPACES ALLOWED)
      *   COL 18    TYPE S=SALE R=RETURN
      * REPORT.OUT: FIXED-COLUMN REPORT.  STDOUT: MESSAGES AND TOTALS.
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT SALES-FILE ASSIGN TO "SALES.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-SALES-STATUS.
           SELECT REPORT-FILE ASSIGN TO "REPORT.OUT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-REPORT-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  SALES-FILE.
       01  SALES-REC.
           05  SL-REGION        PIC X(2).
           05  SL-REP           PIC X(6).
           05  SL-AMT-X         PIC X(9).
           05  SL-AMT REDEFINES SL-AMT-X
                                PIC S9(6)V99 SIGN IS LEADING SEPARATE.
           05  SL-TYPE          PIC X.
               88  TYPE-SALE        VALUE "S".
               88  TYPE-RETURN      VALUE "R".
       FD  REPORT-FILE.
       01  REPORT-REC           PIC X(60).
       WORKING-STORAGE SECTION.
       01  WS-SALES-STATUS      PIC XX.
       01  WS-REPORT-STATUS     PIC XX.
       01  WS-EOF-SW            PIC X VALUE "N".
           88  SALES-EOF            VALUE "Y".
       01  WS-FIRST-SW          PIC X VALUE "Y".
           88  FIRST-RECORD         VALUE "Y".
       01  WS-OVF-SW            PIC X VALUE "N".
           88  GRAND-OVERFLOW       VALUE "Y".
       01  WS-PREV-REGION       PIC X(2) VALUE SPACES.
       01  WS-REC-NO            PIC 9(4) VALUE 0.
       01  WS-REJECTS           PIC 9(4) VALUE 0.
       01  WS-SEQ-ERRORS        PIC 9(4) VALUE 0.
       01  WS-REGION-COUNT      PIC 9(3) VALUE 0.
       01  WS-AMOUNT            PIC S9(6)V99 COMP-3.
       01  WS-COMMISSION        PIC 9(5)V99  COMP-3.
       01  WS-REGION-TOTAL      PIC S9(6)V99 COMP-3 VALUE 0.
       01  WS-GRAND-TOTAL       PIC S9(7)V99 COMP-3 VALUE 0.
       01  WS-COMM-TOTAL        PIC 9(7)V99  COMP-3 VALUE 0.
       01  DETAIL-LINE.
           05  DL-REGION        PIC X(2).
           05  FILLER           PIC X(2).
           05  DL-REP           PIC X(6).
           05  FILLER           PIC X(2).
           05  DL-AMOUNT        PIC ZZZ,ZZ9.99-.
           05  FILLER           PIC X(2).
           05  DL-COMMISSION    PIC ZZ,ZZ9.99.
           05  FILLER           PIC X(2).
           05  DL-TYPE          PIC X(6).
       01  TOTAL-LINE.
           05  TL-LABEL         PIC X(12).
           05  TL-AMOUNT        PIC $$$$,$$9.99CR.
           05  FILLER           PIC X(2).
           05  TL-COUNT         PIC ZZ9.
           05  TL-TEXT          PIC X(6).
       01  GRAND-LINE.
           05  FILLER           PIC X(12) VALUE "GRAND TOTAL".
           05  GL-AMOUNT        PIC *,***,**9.99-.
           05  FILLER           PIC X(2) VALUE SPACES.
           05  GL-SIGNED        PIC ++,+++,++9.99.
           05  FILLER           PIC X(2) VALUE SPACES.
           05  GL-COMM          PIC Z,ZZZ,ZZ9.99DB.
       PROCEDURE DIVISION.
       0000-MAIN.
           OPEN INPUT SALES-FILE
           IF WS-SALES-STATUS NOT = "00"
               DISPLAY "CANNOT OPEN SALES.DAT STATUS " WS-SALES-STATUS
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           OPEN OUTPUT REPORT-FILE
           MOVE "RG  REP          AMOUNT  COMMISSION  TYPE"
               TO REPORT-REC
           WRITE REPORT-REC
           PERFORM UNTIL SALES-EOF
               READ SALES-FILE
                   AT END SET SALES-EOF TO TRUE
                   NOT AT END PERFORM 2000-RECORD THRU 2999-EXIT
               END-READ
           END-PERFORM
           IF NOT FIRST-RECORD
               PERFORM 3000-REGION-BREAK THRU 3099-EXIT
           END-IF
           PERFORM 4000-GRAND-TOTAL
           CLOSE SALES-FILE REPORT-FILE
           EVALUATE TRUE
               WHEN GRAND-OVERFLOW
                   MOVE 12 TO RETURN-CODE
               WHEN WS-REJECTS > 0 OR WS-SEQ-ERRORS > 0
                   MOVE 4 TO RETURN-CODE
               WHEN OTHER
                   CONTINUE
           END-EVALUATE
           STOP RUN.
       2000-RECORD.
           ADD 1 TO WS-REC-NO
           IF SL-AMT-X (1:1) = SPACE
               MOVE "+" TO SL-AMT-X (1:1)
           END-IF
           INSPECT SL-AMT-X (2:8) REPLACING LEADING SPACE BY "0"
           IF SL-AMT-X (2:8) IS NOT NUMERIC
              OR NOT (SL-AMT-X (1:1) = "+" OR "-")
               DISPLAY "RECORD " WS-REC-NO " REJECTED: BAD AMOUNT ["
                       SL-AMT-X "]"
               ADD 1 TO WS-REJECTS
               GO TO 2999-EXIT
           END-IF
           IF NOT (TYPE-SALE OR TYPE-RETURN) OR SL-REGION = SPACES
               DISPLAY "RECORD " WS-REC-NO " REJECTED: BAD TYPE/REGION"
               ADD 1 TO WS-REJECTS
               GO TO 2999-EXIT
           END-IF
           IF FIRST-RECORD
               MOVE "N" TO WS-FIRST-SW
               MOVE SL-REGION TO WS-PREV-REGION
           END-IF
           IF SL-REGION NOT = WS-PREV-REGION
               IF SL-REGION < WS-PREV-REGION
                   DISPLAY "RECORD " WS-REC-NO " REGION " SL-REGION
                           " OUT OF SEQUENCE AFTER " WS-PREV-REGION
                   ADD 1 TO WS-SEQ-ERRORS
               END-IF
               PERFORM 3000-REGION-BREAK THRU 3099-EXIT
               MOVE SL-REGION TO WS-PREV-REGION
           END-IF
           MOVE SL-AMT TO WS-AMOUNT
           MOVE SPACES TO DETAIL-LINE
           IF TYPE-RETURN
               MOVE "RETURN" TO DL-TYPE
               IF WS-AMOUNT IS POSITIVE
                   MULTIPLY -1 BY WS-AMOUNT
               END-IF
           ELSE
               MOVE "SALE" TO DL-TYPE
           END-IF
           EVALUATE TRUE
               WHEN WS-AMOUNT <= 0
                   MOVE 0 TO WS-COMMISSION
               WHEN WS-AMOUNT < 1000
                   COMPUTE WS-COMMISSION ROUNDED = WS-AMOUNT * 0.02
               WHEN WS-AMOUNT < 10000
                   COMPUTE WS-COMMISSION ROUNDED = WS-AMOUNT * 0.035
               WHEN OTHER
                   COMPUTE WS-COMMISSION ROUNDED = WS-AMOUNT * 0.05
           END-EVALUATE
           ADD 1 TO WS-REGION-COUNT
      *    NO SIZE ERROR: THE REGION TOTAL WRAPS AT 999,999.99.
           ADD WS-AMOUNT TO WS-REGION-TOTAL
           ADD WS-COMMISSION TO WS-COMM-TOTAL
           ADD WS-AMOUNT TO WS-GRAND-TOTAL
               ON SIZE ERROR
                   DISPLAY "RECORD " WS-REC-NO " GRAND TOTAL OVERFLOW"
                   SET GRAND-OVERFLOW TO TRUE
           END-ADD
           MOVE SL-REGION TO DL-REGION
           MOVE SL-REP TO DL-REP
           MOVE WS-AMOUNT TO DL-AMOUNT
           MOVE WS-COMMISSION TO DL-COMMISSION
           WRITE REPORT-REC FROM DETAIL-LINE.
       2999-EXIT.
           EXIT.
       3000-REGION-BREAK.
           MOVE SPACES TO TOTAL-LINE
           STRING "REGION " WS-PREV-REGION DELIMITED BY SIZE
               INTO TL-LABEL
           MOVE WS-REGION-TOTAL TO TL-AMOUNT
           MOVE WS-REGION-COUNT TO TL-COUNT
           MOVE " ITEMS" TO TL-TEXT
           WRITE REPORT-REC FROM TOTAL-LINE
           IF WS-REGION-TOTAL IS NEGATIVE
               DISPLAY "REGION " WS-PREV-REGION " NET NEGATIVE "
                       WS-REGION-TOTAL
           END-IF.
      *    FALLS THROUGH: RESET THE REGION ACCUMULATORS.
       3050-RESET.
           MOVE ZERO TO WS-REGION-TOTAL WS-REGION-COUNT.
       3099-EXIT.
           EXIT.
       4000-GRAND-TOTAL.
           MOVE WS-GRAND-TOTAL TO GL-AMOUNT GL-SIGNED
           MOVE WS-COMM-TOTAL TO GL-COMM
           WRITE REPORT-REC FROM GRAND-LINE
           DISPLAY "RECORDS " WS-REC-NO " REJECTED " WS-REJECTS
                   " SEQUENCE ERRORS " WS-SEQ-ERRORS
           DISPLAY "GRAND TOTAL " GL-SIGNED " COMMISSION " GL-COMM.
