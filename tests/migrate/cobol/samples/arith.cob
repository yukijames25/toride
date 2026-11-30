       IDENTIFICATION DIVISION.
       PROGRAM-ID. ARITH.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  A              PIC S9(4)V99 VALUE 12.34.
       01  B              PIC S9(4)V99 VALUE 5.
       01  C              PIC S9(4)V99 VALUE 0.
       01  D              PIC S9(4) VALUE 0.
       01  Q              PIC S9(4) VALUE 0.
       01  R              PIC S9(4) VALUE 0.
       01  SMALL          PIC 99 VALUE 0.
       01  P              PIC S9(5)V9(3) COMP-3 VALUE 0.
       01  BIN            PIC S9(9) COMP VALUE 100.
       01  TBL.
           05  T-N        PIC 9(3) OCCURS 3 TIMES.
       01  I              PIC 9 VALUE 2.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ADD 1 TO D.
           ADD A B TO C D.
           ADD A, B, 10 GIVING C.
           ADD A TO B GIVING C ROUNDED D.
           ADD 1.5 TO C ROUNDED D ROUNDED.
           ADD 99 TO SMALL
               ON SIZE ERROR DISPLAY "ADD OVERFLOW"
               NOT ON SIZE ERROR DISPLAY "ADD OK"
           END-ADD.
           ADD 50 TO SMALL
               SIZE ERROR DISPLAY "ADD OVERFLOW 2".
           SUBTRACT 1 FROM D.
           SUBTRACT A B FROM C D.
           SUBTRACT A 1 FROM B GIVING C ROUNDED.
           SUBTRACT 2 FROM 10 GIVING D Q
               NOT SIZE ERROR DISPLAY "SUB OK"
           END-SUBTRACT.
           MULTIPLY 2 BY D.
           MULTIPLY A BY B GIVING C ROUNDED.
           MULTIPLY A BY C ROUNDED D
               ON SIZE ERROR DISPLAY "MUL OVERFLOW"
           END-MULTIPLY.
           MULTIPLY 1.5 BY 3 GIVING P Q.
           MOVE 17 TO D.
           DIVIDE 2 INTO D.
           DIVIDE 3 INTO D ROUNDED Q.
           DIVIDE 5 INTO 17 GIVING Q REMAINDER R.
           DIVIDE 17 BY 5 GIVING Q ROUNDED REMAINDER R.
           DIVIDE A BY B GIVING C ROUNDED P ROUNDED.
           DIVIDE D BY ZERO GIVING Q
               ON SIZE ERROR DISPLAY "DIV BY ZERO"
               NOT ON SIZE ERROR DISPLAY "DIV OK"
           END-DIVIDE.
           COMPUTE C = A + B.
           COMPUTE C ROUNDED = (A + B) * 2 - A / 3.
           COMPUTE D Q = 2 ** 3 ** 2.
           COMPUTE D = - 3 ** 2.
           COMPUTE D = -A + +B.
           COMPUTE P ROUNDED = A * (B - 1.005) / (2 + I)
               ON SIZE ERROR DISPLAY "COMPUTE OVERFLOW"
               NOT ON SIZE ERROR DISPLAY "COMPUTE OK"
           END-COMPUTE.
           COMPUTE SMALL = 1000
               ON SIZE ERROR DISPLAY "COMPUTE OVERFLOW 2".
           MOVE 7 TO T-N (1) T-N (2) T-N (3).
           COMPUTE T-N (I + 1) = T-N (I) * T-N (1) + BIN.
           ADD T-N (1) T-N (I) TO T-N (3).
           COMPUTE D EQUAL FUNCTION MOD (17 5) + FUNCTION REM (17, 5)
               + FUNCTION INTEGER (-2.5) + FUNCTION INTEGER-PART (-2.5)
               + FUNCTION MAX (A B 3) + FUNCTION MIN (A, B)
               + FUNCTION ABS (-4) + FUNCTION LENGTH (TBL)
               + FUNCTION NUMVAL (" 12.5 ").
           DISPLAY A " " B " " C " " D " " Q " " R " " SMALL " " P.
           DISPLAY T-N (1) T-N (2) T-N (3) " " BIN.
           STOP RUN.
