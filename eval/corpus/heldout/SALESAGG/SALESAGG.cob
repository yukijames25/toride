       IDENTIFICATION DIVISION.
       PROGRAM-ID. SALESAGG.
      *****************************************************************
      * DAILY SALES SUMMARY WITH CONTROL BREAKS                       *
      *   SALESTX.DAT (SORTED BY REGION, BRANCH) -> REPORT ON SYSOUT  *
      *                                          -> SUMMARY.DAT       *
      * BREAK LEVELS: BRANCH (MINOR), REGION (MAJOR), GRAND TOTAL.    *
      * A REGION CHANGE RUNS THE BRANCH BREAK AND FALLS THROUGH INTO  *
      * THE REGION BREAK.                                             *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT TX-FILE ASSIGN TO "SALESTX.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-TX-STAT.
           SELECT SUM-FILE ASSIGN TO "SUMMARY.DAT"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  TX-FILE.
       01  TX-REC.
           05  TX-KEY.
               10  TX-REGION       PIC X(2).
               10  TX-BRANCH       PIC X(4).
           05  TX-BR-NAME          PIC X(10).
           05  TX-PRODUCT          PIC X(5).
           05  TX-QTY-X            PIC X(4).
           05  TX-QTY REDEFINES TX-QTY-X PIC 9(4).
           05  TX-SIGN             PIC X.
           05  TX-AMT-X            PIC X(8).
           05  TX-AMT REDEFINES TX-AMT-X PIC 9(8).
       FD  SUM-FILE.
       01  SUM-REC.
           05  SM-REGION           PIC X(2).
           05  SM-BRANCH           PIC X(4).
           05  SM-NAME             PIC X(10).
           05  SM-QTY              PIC 9(6).
           05  SM-AMOUNT           PIC S9(9).
           05  SM-RETURNS          PIC 9(3).
       WORKING-STORAGE SECTION.
       77  WS-TX-STAT              PIC XX.
       77  WS-EOF-SW               PIC X VALUE "N".
           88  TX-EOF                  VALUE "Y".
       77  WS-FIRST-SW             PIC X VALUE "Y".
           88  FIRST-RECORD            VALUE "Y".
       77  WS-LINE                 PIC 9(5) VALUE 0.
       77  WS-ERRORS               PIC 9(5) VALUE 0.
       77  WS-TBL-CNT              PIC 99 VALUE 0.
       77  WS-X                    PIC 99 VALUE 0.
       01  WS-PREV-KEY.
           05  PREV-REGION         PIC X(2).
           05  PREV-BRANCH         PIC X(4).
       01  WS-BR-NAME              PIC X(10).
       01  WS-BRANCH-TOTALS.
           05  WS-BR-QTY           PIC 9(6) VALUE 0.
           05  WS-BR-AMT           PIC S9(9) VALUE 0.
           05  WS-BR-RETURNS       PIC 9(3) VALUE 0.
           05  WS-BR-AVG           PIC S9(6)V99 VALUE 0.
       01  WS-REGION-TOTALS.
           05  WS-RG-QTY           PIC 9(7) VALUE 0.
           05  WS-RG-AMT           PIC S9(9) VALUE 0.
           05  WS-RG-BRANCHES      PIC 9(3) VALUE 0.
       01  WS-GRAND-TOTALS.
           05  WS-GR-QTY           PIC 9(8) VALUE 0.
           05  WS-GR-AMT           PIC S9(10) VALUE 0.
       01  SHARE-TABLE.
           05  SHARE-ENTRY OCCURS 20 TIMES.
               10  SH-KEY          PIC X(6).
               10  SH-NAME         PIC X(10).
               10  SH-AMT          PIC S9(9).
       01  WS-SHARE                PIC S9(3)V9 VALUE 0.
       01  BRANCH-LINE.
           05  FILLER              PIC X(2) VALUE SPACES.
           05  BL-REGION           PIC X(2).
           05  FILLER              PIC X VALUE "-".
           05  BL-BRANCH           PIC X(4).
           05  FILLER              PIC X VALUE SPACE.
           05  BL-NAME             PIC X(10).
           05  BL-QTY              PIC ZZZ,ZZ9.
           05  BL-AMT              PIC ZZZZ,ZZZ,ZZ9-.
           05  BL-AVG              PIC ZZZ,ZZ9.99-.
           05  FILLER              PIC X(5) VALUE " RET ".
           05  BL-RETURNS          PIC ZZ9.
       01  REGION-LINE.
           05  FILLER              PIC X(9) VALUE "* REGION ".
           05  RL-REGION           PIC X(2).
           05  FILLER              PIC X(10) VALUE " BRANCHES ".
           05  RL-BRANCHES         PIC ZZ9.
           05  RL-QTY              PIC Z,ZZZ,ZZ9.
           05  RL-AMT              PIC ****,***,**9CR.
       01  GRAND-LINE.
           05  FILLER              PIC X(24) VALUE "** GRAND TOTAL".
           05  GL-QTY              PIC ZZ,ZZZ,ZZ9.
           05  GL-AMT              PIC -,---,---,--9.
       01  WS-SHARE-EDIT           PIC ---9.9.
       PROCEDURE DIVISION.
       0000-MAIN.
           OPEN INPUT TX-FILE.
           IF WS-TX-STAT NOT = "00"
               DISPLAY "SALESAGG: NO INPUT FILE, STATUS " WS-TX-STAT
               MOVE 12 TO RETURN-CODE
               STOP RUN.
           OPEN OUTPUT SUM-FILE.
           DISPLAY "SALES SUMMARY BY REGION AND BRANCH".
           PERFORM 1000-READ THRU 1000-EXIT.
           PERFORM 2000-PROCESS THRU 2000-EXIT UNTIL TX-EOF.
           IF FIRST-RECORD
               DISPLAY "NO VALID SALES DATA"
               MOVE 2 TO RETURN-CODE
               GO TO 0000-CLOSE.
           PERFORM 3000-BRANCH-BREAK THRU 3100-EXIT.
           MOVE WS-GR-QTY TO GL-QTY.
           MOVE WS-GR-AMT TO GL-AMT.
           DISPLAY GRAND-LINE.
           PERFORM 4000-SHARE THRU 4000-EXIT
               VARYING WS-X FROM 1 BY 1 UNTIL WS-X > WS-TBL-CNT.
           IF WS-ERRORS > 0
               DISPLAY "LINES SKIPPED " WS-ERRORS
               MOVE 4 TO RETURN-CODE.
       0000-CLOSE.
           CLOSE TX-FILE SUM-FILE.
           STOP RUN.
       1000-READ.
           MOVE SPACES TO TX-REC.
           READ TX-FILE AT END
               MOVE "Y" TO WS-EOF-SW
               GO TO 1000-EXIT.
           ADD 1 TO WS-LINE.
       1000-EXIT.
           EXIT.
       2000-PROCESS.
           IF TX-QTY-X NOT NUMERIC OR TX-AMT-X NOT NUMERIC
               DISPLAY "LINE " WS-LINE " INVALID DATA - SKIPPED"
               ADD 1 TO WS-ERRORS
               GO TO 2000-READ.
           IF TX-SIGN NOT = "+" AND NOT = "-" AND NOT = SPACE
               DISPLAY "LINE " WS-LINE " INVALID SIGN - SKIPPED"
               ADD 1 TO WS-ERRORS
               GO TO 2000-READ.
           IF FIRST-RECORD
               MOVE "N" TO WS-FIRST-SW
               GO TO 2000-NEW-KEY.
           IF TX-KEY < WS-PREV-KEY
               DISPLAY "LINE " WS-LINE " OUT OF SEQUENCE - SKIPPED"
               ADD 1 TO WS-ERRORS
               GO TO 2000-READ.
           IF TX-KEY = WS-PREV-KEY
               GO TO 2000-ACCUMULATE.
           IF TX-REGION NOT = PREV-REGION
               PERFORM 3000-BRANCH-BREAK THRU 3100-EXIT
           ELSE
               PERFORM 3000-BRANCH-BREAK THRU 3000-EXIT.
       2000-NEW-KEY.
           MOVE TX-KEY TO WS-PREV-KEY.
           MOVE TX-BR-NAME TO WS-BR-NAME.
       2000-ACCUMULATE.
      *    SERVICE AND SUNDRY LINES CARRY MONEY BUT NO UNIT COUNT
           IF TX-PRODUCT NOT = "MISC" AND TX-PRODUCT NOT = "SVC"
               ADD TX-QTY TO WS-BR-QTY.
           IF TX-SIGN = "-"
               SUBTRACT TX-AMT FROM WS-BR-AMT
               ADD 1 TO WS-BR-RETURNS
           ELSE
               ADD TX-AMT TO WS-BR-AMT.
       2000-READ.
           PERFORM 1000-READ THRU 1000-EXIT.
       2000-EXIT.
           EXIT.
       3000-BRANCH-BREAK.
           DIVIDE WS-BR-AMT BY WS-BR-QTY GIVING WS-BR-AVG ROUNDED
               ON SIZE ERROR MOVE ZERO TO WS-BR-AVG.
           MOVE PREV-REGION TO BL-REGION SM-REGION.
           MOVE PREV-BRANCH TO BL-BRANCH SM-BRANCH.
           MOVE WS-BR-NAME TO BL-NAME SM-NAME.
           MOVE WS-BR-QTY TO BL-QTY SM-QTY.
           MOVE WS-BR-AMT TO BL-AMT SM-AMOUNT.
           MOVE WS-BR-AVG TO BL-AVG.
           MOVE WS-BR-RETURNS TO BL-RETURNS SM-RETURNS.
           DISPLAY BRANCH-LINE.
           WRITE SUM-REC.
           IF WS-TBL-CNT < 20
               ADD 1 TO WS-TBL-CNT
               MOVE WS-PREV-KEY TO SH-KEY (WS-TBL-CNT)
               MOVE WS-BR-NAME TO SH-NAME (WS-TBL-CNT)
               MOVE WS-BR-AMT TO SH-AMT (WS-TBL-CNT).
           ADD WS-BR-QTY TO WS-RG-QTY.
           ADD WS-BR-AMT TO WS-RG-AMT.
           ADD 1 TO WS-RG-BRANCHES.
           MOVE ZERO TO WS-BR-QTY WS-BR-AMT WS-BR-RETURNS.
       3000-EXIT.
           EXIT.
       3100-REGION-BREAK.
           MOVE PREV-REGION TO RL-REGION.
           MOVE WS-RG-BRANCHES TO RL-BRANCHES.
           MOVE WS-RG-QTY TO RL-QTY.
           MOVE WS-RG-AMT TO RL-AMT.
           DISPLAY REGION-LINE.
           ADD WS-RG-QTY TO WS-GR-QTY.
           ADD WS-RG-AMT TO WS-GR-AMT.
           MOVE ZERO TO WS-RG-QTY WS-RG-AMT WS-RG-BRANCHES.
       3100-EXIT.
           EXIT.
       4000-SHARE.
           COMPUTE WS-SHARE ROUNDED =
               SH-AMT (WS-X) * 100 / WS-GR-AMT
               ON SIZE ERROR
                   DISPLAY "SHARE " SH-KEY (WS-X) " "
                       SH-NAME (WS-X) (1:6) "   N/A"
                   GO TO 4000-EXIT.
           MOVE WS-SHARE TO WS-SHARE-EDIT.
           DISPLAY "SHARE " SH-KEY (WS-X) " " SH-NAME (WS-X) (1:6)
               WS-SHARE-EDIT "%".
       4000-EXIT.
           EXIT.
