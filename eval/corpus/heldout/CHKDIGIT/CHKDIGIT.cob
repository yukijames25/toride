       IDENTIFICATION DIVISION.
       PROGRAM-ID. CHKDIGIT.
      *****************************************************************
      * ACCOUNT / REFERENCE NUMBER CHECK DIGIT VERIFICATION           *
      *   LUHN   MODULUS 10 "DOUBLE-ADD-DOUBLE", 12 TO 19 DIGITS      *
      *   MOD11  MODULUS 11, WEIGHTS 10..2, 9 DIGITS + CHECK (0-9,X)  *
      *   BANK7  MODULUS 10, WEIGHTS 3-1-3-1-3-1, 6 DIGITS + CHECK    *
      * HYPHENS IN THE NUMBER ARE IGNORED.                            *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  IN-LINE.
           05  IN-SCHEME           PIC X(5).
           05  IN-SEP              PIC X.
           05  IN-NUMBER           PIC X(24).
           05  FILLER              PIC X(10).
       01  WS-SCHEME               PIC X(5).
           88  SCHEME-LUHN             VALUE "LUHN".
           88  SCHEME-MOD11            VALUE "MOD11".
           88  SCHEME-BANK7            VALUE "BANK7".
       01  WEIGHT-DATA             PIC X(6) VALUE "313131".
       01  WEIGHT-TABLE REDEFINES WEIGHT-DATA.
           05  BANK-WEIGHT         PIC 9 OCCURS 6 TIMES.
       01  WS-SWITCHES.
           05  WS-FINISHED         PIC X VALUE "N".
               88  FINISHED            VALUE "Y".
           05  WS-FORMAT-SW        PIC X VALUE "Y".
               88  FORMAT-OK           VALUE "Y".
               88  FORMAT-BAD          VALUE "N".
       01  WS-FIELDS.
           05  WS-LINES            PIC 9(3) VALUE 0.
           05  WS-VALID-CNT        PIC 9(3) VALUE 0.
           05  WS-INVALID-CNT      PIC 9(3) VALUE 0.
           05  WS-FORMAT-CNT       PIC 9(3) VALUE 0.
           05  WS-HYPHENS          PIC 99 VALUE 0.
           05  WS-PARTS            PIC 99 VALUE 0.
           05  WS-PART-1           PIC X(24).
           05  WS-PART-2           PIC X(24).
           05  WS-DIGITS           PIC X(20).
           05  WS-LEN              PIC 99 VALUE 0.
           05  WS-P                PIC 99 VALUE 0.
           05  WS-CHAR             PIC X.
           05  WS-D                PIC 9.
           05  WS-PRODUCT          PIC 99 VALUE 0.
           05  WS-SUM              PIC 9(4) VALUE 0.
           05  WS-QUOT             PIC 9(4) VALUE 0.
           05  WS-REM              PIC 99 VALUE 0.
           05  WS-CHECK-N          PIC 99 VALUE 0.
           05  WS-EXPECTED         PIC X.
           05  WS-ACTUAL           PIC X.
           05  WS-DOUBLE-SW        PIC X.
               88  DOUBLE-THIS         VALUE "Y".
           05  WS-MASK             PIC X(20).
           05  WS-ERROR-TEXT       PIC X(30).
       PROCEDURE DIVISION.
       A-MAIN SECTION.
       A-010.
           PERFORM B-ONE-LINE UNTIL FINISHED OR WS-LINES >= 200.
           DISPLAY "VALID " WS-VALID-CNT " INVALID " WS-INVALID-CNT
               " FORMAT ERRORS " WS-FORMAT-CNT.
           IF WS-FORMAT-CNT > 0
               MOVE 8 TO RETURN-CODE
           ELSE
               IF WS-INVALID-CNT > 0
                   MOVE 4 TO RETURN-CODE
               END-IF
           END-IF.
           STOP RUN.
       B-ONE-LINE SECTION.
       B-010.
           MOVE SPACES TO IN-LINE.
           ACCEPT IN-LINE.
           IF IN-LINE = SPACES OR IN-SCHEME = "QUIT"
               SET FINISHED TO TRUE
               GO TO B-EXIT
           END-IF.
           ADD 1 TO WS-LINES.
           SET FORMAT-OK TO TRUE.
           MOVE FUNCTION UPPER-CASE (IN-SCHEME) TO WS-SCHEME.
           PERFORM C-EXTRACT-DIGITS.
           IF FORMAT-OK
               EVALUATE TRUE
                   WHEN SCHEME-LUHN
                       PERFORM D-LUHN
                   WHEN SCHEME-MOD11
                       PERFORM E-MOD11
                   WHEN SCHEME-BANK7
                       PERFORM F-BANK7
                   WHEN OTHER
                       MOVE "UNKNOWN SCHEME" TO WS-ERROR-TEXT
                       SET FORMAT-BAD TO TRUE
               END-EVALUATE
           END-IF.
           IF FORMAT-BAD
               ADD 1 TO WS-FORMAT-CNT
               DISPLAY IN-SCHEME " [" IN-NUMBER "] FORMAT ERROR: "
                   WS-ERROR-TEXT
           ELSE
               PERFORM G-REPORT
           END-IF.
       B-EXIT.
           EXIT.
       C-EXTRACT-DIGITS SECTION.
       C-010.
           MOVE SPACES TO WS-DIGITS WS-PART-1 WS-PART-2.
           MOVE ZERO TO WS-LEN WS-HYPHENS WS-PARTS.
           IF IN-SEP NOT = SPACE OR IN-NUMBER (1:1) = SPACE
               MOVE "NUMBER MUST START IN COLUMN 7" TO WS-ERROR-TEXT
               SET FORMAT-BAD TO TRUE
               GO TO C-EXIT
           END-IF.
           UNSTRING IN-NUMBER DELIMITED BY ALL SPACE
               INTO WS-PART-1 WS-PART-2
               TALLYING IN WS-PARTS
           END-UNSTRING.
           IF WS-PART-2 NOT = SPACES
               MOVE "EMBEDDED BLANK IN NUMBER" TO WS-ERROR-TEXT
               SET FORMAT-BAD TO TRUE
               GO TO C-EXIT
           END-IF.
           INSPECT WS-PART-1 TALLYING WS-HYPHENS FOR ALL "-".
           PERFORM VARYING WS-P FROM 1 BY 1 UNTIL WS-P > 24
               MOVE WS-PART-1 (WS-P:1) TO WS-CHAR
               EVALUATE TRUE
                   WHEN WS-CHAR = "-" OR WS-CHAR = SPACE
                       CONTINUE
                   WHEN WS-CHAR IS NUMERIC
                   WHEN (WS-CHAR = "X" OR "x") AND SCHEME-MOD11
                       IF WS-LEN = 20
                           MOVE "MORE THAN 20 DIGITS" TO WS-ERROR-TEXT
                           SET FORMAT-BAD TO TRUE
                       ELSE
                           ADD 1 TO WS-LEN
                           MOVE WS-CHAR TO WS-DIGITS (WS-LEN:1)
                       END-IF
                   WHEN OTHER
                       MOVE SPACES TO WS-ERROR-TEXT
                       STRING "BAD CHARACTER AT POSITION " WS-P
                           DELIMITED BY SIZE INTO WS-ERROR-TEXT
                       SET FORMAT-BAD TO TRUE
               END-EVALUATE
               IF FORMAT-BAD
                   EXIT PERFORM
               END-IF
           END-PERFORM.
           INSPECT WS-DIGITS REPLACING ALL "x" BY "X".
       C-EXIT.
           EXIT.
       D-LUHN SECTION.
       D-010.
           IF WS-LEN < 12 OR WS-LEN > 19
               MOVE "LUHN NEEDS 12-19 DIGITS" TO WS-ERROR-TEXT
               SET FORMAT-BAD TO TRUE
               GO TO D-EXIT
           END-IF.
           MOVE ZERO TO WS-SUM.
           MOVE "Y" TO WS-DOUBLE-SW.
           COMPUTE WS-P = WS-LEN - 1.
           PERFORM UNTIL WS-P = 0
               MOVE WS-DIGITS (WS-P:1) TO WS-D
               IF DOUBLE-THIS
                   COMPUTE WS-PRODUCT = WS-D * 2
                   IF WS-PRODUCT > 9
                       SUBTRACT 9 FROM WS-PRODUCT
                   END-IF
                   MOVE "N" TO WS-DOUBLE-SW
               ELSE
                   MOVE WS-D TO WS-PRODUCT
                   MOVE "Y" TO WS-DOUBLE-SW
               END-IF
               ADD WS-PRODUCT TO WS-SUM
               SUBTRACT 1 FROM WS-P
           END-PERFORM.
           DIVIDE WS-SUM BY 10 GIVING WS-QUOT REMAINDER WS-REM.
           COMPUTE WS-CHECK-N = 10 - WS-REM.
           IF WS-CHECK-N = 10
               MOVE 0 TO WS-CHECK-N
           END-IF.
           MOVE WS-CHECK-N TO WS-D.
           MOVE WS-D TO WS-EXPECTED.
       D-EXIT.
           EXIT.
       E-MOD11 SECTION.
       E-010.
           IF WS-LEN NOT = 10
               MOVE "MOD11 NEEDS 10 CHARACTERS" TO WS-ERROR-TEXT
               SET FORMAT-BAD TO TRUE
               GO TO E-EXIT
           END-IF.
           IF WS-DIGITS (1:9) NOT NUMERIC
               MOVE "X ALLOWED ONLY AS CHECK DIGIT" TO WS-ERROR-TEXT
               SET FORMAT-BAD TO TRUE
               GO TO E-EXIT
           END-IF.
           MOVE ZERO TO WS-SUM.
           PERFORM VARYING WS-P FROM 1 BY 1 UNTIL WS-P > 9
               MOVE WS-DIGITS (WS-P:1) TO WS-D
               COMPUTE WS-SUM = WS-SUM + WS-D * (11 - WS-P)
           END-PERFORM.
           DIVIDE WS-SUM BY 11 GIVING WS-QUOT REMAINDER WS-REM.
           COMPUTE WS-CHECK-N = 11 - WS-REM.
           EVALUATE WS-CHECK-N
               WHEN 11
                   MOVE "0" TO WS-EXPECTED
               WHEN 10
                   MOVE "X" TO WS-EXPECTED
               WHEN OTHER
                   MOVE WS-CHECK-N TO WS-D
                   MOVE WS-D TO WS-EXPECTED
           END-EVALUATE.
       E-EXIT.
           EXIT.
       F-BANK7 SECTION.
       F-010.
           IF WS-LEN NOT = 7
               MOVE "BANK7 NEEDS 7 DIGITS" TO WS-ERROR-TEXT
               SET FORMAT-BAD TO TRUE
               GO TO F-EXIT
           END-IF.
           MOVE ZERO TO WS-SUM.
           PERFORM VARYING WS-P FROM 1 BY 1 UNTIL WS-P > 6
               MOVE WS-DIGITS (WS-P:1) TO WS-D
               COMPUTE WS-SUM = WS-SUM + WS-D * BANK-WEIGHT (WS-P)
           END-PERFORM.
           COMPUTE WS-REM = FUNCTION MOD (WS-SUM, 10).
           IF WS-REM = 0
               MOVE "0" TO WS-EXPECTED
           ELSE
               COMPUTE WS-D = 10 - WS-REM
               MOVE WS-D TO WS-EXPECTED
           END-IF.
       F-EXIT.
           EXIT.
       G-REPORT SECTION.
       G-010.
           MOVE WS-DIGITS (WS-LEN:1) TO WS-ACTUAL.
           MOVE SPACES TO WS-MASK.
           IF WS-LEN > 4
               MOVE ALL "*" TO WS-MASK (1:WS-LEN - 4)
               MOVE WS-DIGITS (WS-LEN - 3:4) TO WS-MASK (WS-LEN - 3:4)
           ELSE
               MOVE WS-DIGITS TO WS-MASK
           END-IF.
           IF WS-ACTUAL = WS-EXPECTED
               ADD 1 TO WS-VALID-CNT
               DISPLAY WS-SCHEME " " WS-MASK " LEN " WS-LEN
                   " HYPHENS " WS-HYPHENS " VALID"
           ELSE
               ADD 1 TO WS-INVALID-CNT
               DISPLAY WS-SCHEME " " WS-MASK " LEN " WS-LEN
                   " HYPHENS " WS-HYPHENS " INVALID - CHECK DIGIT "
                   WS-ACTUAL " EXPECTED " WS-EXPECTED
           END-IF.
       G-EXIT.
           EXIT.
