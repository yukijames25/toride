       IDENTIFICATION DIVISION.
       PROGRAM-ID. LAYOUT.
       AUTHOR. TORIDE TESTS.
       ENVIRONMENT DIVISION.
       CONFIGURATION SECTION.
       SOURCE-COMPUTER. LINUX.
       OBJECT-COMPUTER. LINUX.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       77  W-COUNT            PIC 9(4) VALUE 12.
       01  W-NUMS.
           05  N-DISP         PIC 9(5).
           05  N-SDISP        PIC S9(5)V99 VALUE -123.45.
           05  N-LEAD         PIC S9(3) SIGN IS LEADING.
           05  N-TSEP         PIC S9(3) SIGN TRAILING SEPARATE.
           05  N-LSEP         PIC S9(3)V9 SIGN IS LEADING SEPARATE
                                           CHARACTER.
           05  N-B1           PIC 9 COMP.
           05  N-B2           PIC S99 BINARY.
           05  N-B4           PIC S9(4) COMP VALUE +7.
           05  N-B9           PIC S9(9) COMP-4.
           05  N-B10          PIC 9(10) USAGE IS COMPUTATIONAL.
           05  N-B18          PIC S9(18) USAGE COMP.
           05  N-P1           PIC 9 COMP-3.
           05  N-P4           PIC S9(4) PACKED-DECIMAL.
           05  N-P7           PIC S9(5)V99 COMPUTATIONAL-3 VALUE 1.5.
           05  N-GRP COMP.
               10  N-G1       PIC 9(3).
               10  N-G2       PIC S9(8).
           05  N-SGRP SIGN IS TRAILING SEPARATE.
               10  N-S1       PIC S9(2).
               10  N-S2       PIC 9(2).
       01  W-TEXT.
           05  T-X            PIC X(10) VALUE "HELLO".
           05  T-A            PIC A(4) VALUE "ABCD".
           05  T-XA           PIC XXA9.
           05  T-JUST         PIC X(6) JUSTIFIED RIGHT.
           05  T-JUST2        PIC X(4) JUST.
           05  FILLER         PIC X(2) VALUE SPACES.
           05                 PIC X(3) VALUE ALL "*".
           05  T-HI           PIC X(2) VALUE HIGH-VALUES.
           05  T-LO           PIC X(2) VALUE LOW-VALUE.
           05  T-Q            PIC X VALUE QUOTE.
           05  T-Z            PIC X(3) VALUE ZEROS.
           05  T-HEX          PIC X(2) VALUE X"4142".
       01  W-EDIT.
           05  E-Z            PIC ZZ,ZZ9.99.
           05  E-CR           PIC Z(3),ZZ9.99CR.
           05  E-DB           PIC 9(3).99DB.
           05  E-STAR         PIC **,**9.99.
           05  E-FLOAT        PIC $$$,$$9.99-.
           05  E-PLUS         PIC +++9.
           05  E-MINUS        PIC ---,--9.
           05  E-LEADP        PIC +9(4).
           05  E-DATE         PIC 99/99/9999.
           05  E-B            PIC 9(3)B9(3).
           05  E-ZERO         PIC 9(2)0.
           05  E-BWZ          PIC 9(4) BLANK WHEN ZERO.
           05  E-BWZ2         PIC ZZZ9 BLANK ZERO.
           05  E-AE           PIC XXBXX.
           05  E-AE2          PIC X(2)/X(2)0.
       01  W-TABLES.
           05  TB-SIMPLE      PIC 9(3) OCCURS 5 TIMES.
           05  TB-ROW OCCURS 3 TIMES INDEXED BY RX.
               10  TB-KEY     PIC X(2).
               10  TB-COL OCCURS 4 INDEXED BY CX CX2.
                   15  TB-CELL    PIC S9(3) COMP-3.
                   15  TB-FLAG    PIC X.
                       88  TB-ON      VALUE "Y".
                       88  TB-OFF     VALUE "N" " ".
               10  TB-TAIL    PIC 9.
           05  TB-SORTED OCCURS 6 TIMES
                   ASCENDING KEY IS TS-CODE
                   INDEXED BY SX.
               10  TS-CODE    PIC 9(3).
               10  TS-NAME    PIC X(5).
       01  W-REDEF.
           05  R-DATE         PIC 9(8) VALUE 20240131.
           05  R-DATE-X REDEFINES R-DATE.
               10  R-YEAR     PIC 9(4).
               10  R-MONTH    PIC 99.
               10  R-DAY      PIC 99.
           05  R-DATE-C REDEFINES R-DATE PIC X(8).
           05  R-AFTER        PIC X(3).
           05  R-PAIR.
               10  R-P1       PIC X(4).
               10  R-P2 REDEFINES R-P1 PIC 9(4).
               10  R-P3       PIC X.
       01  W-WHOLE            PIC X(12) VALUE "ABCDEFGHIJKL".
       01  W-HALVES REDEFINES W-WHOLE.
           05  W-HALF1        PIC X(6).
           05  W-HALF2        PIC X(6).
       01  W-COND.
           05  C-STATUS       PIC X VALUE "A".
               88  C-ACTIVE       VALUE "A".
               88  C-CLOSED       VALUE "C" "D".
               88  C-LETTER       VALUE "A" THRU "Z".
           05  C-GRADE        PIC 99 VALUE 75.
               88  C-FAIL         VALUES ARE 0 THRU 59.
               88  C-PASS         VALUE 60 THROUGH 89, 95.
               88  C-TOP          VALUE 90 THRU 94 96 THRU 99.
           05  C-BLANK        PIC X(3).
               88  C-EMPTY        VALUE SPACES.
               88  C-ZERO         VALUE ZERO.
       01  W-DUP-A.
           05  D-ID           PIC 9(3) VALUE 1.
           05  D-SUB.
               10  D-NAME     PIC X(4) VALUE "AAAA".
       01  W-DUP-B.
           05  D-ID           PIC 9(3) VALUE 2.
           05  D-SUB.
               10  D-NAME     PIC X(4) VALUE "BBBB".
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY D-ID OF W-DUP-A " " D-ID IN W-DUP-B.
           DISPLAY D-NAME OF D-SUB OF W-DUP-A " "
                   D-NAME OF W-DUP-B.
           MOVE 5 TO TB-CELL (2, 3).
           SET RX TO 2.
           SET CX TO 3.
           DISPLAY TB-CELL (RX, CX) " " TB-CELL (RX CX + 1).
           MOVE "Y" TO TB-FLAG (1 1).
           IF TB-ON (1, 1) DISPLAY "ON".
           DISPLAY R-YEAR "-" R-MONTH "-" R-DAY.
           DISPLAY W-HALF2.
           IF C-ACTIVE AND C-PASS AND NOT C-EMPTY DISPLAY "COND".
           DISPLAY N-SDISP " " N-B4 " " N-P7 " " W-COUNT.
           DISPLAY LENGTH OF W-NUMS " " LENGTH OF W-TABLES.
           STOP RUN.
