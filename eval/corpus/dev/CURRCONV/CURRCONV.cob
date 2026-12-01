       IDENTIFICATION DIVISION.
       PROGRAM-ID. CURRCONV.
      *****************************************************************
      * CURRENCY CONVERSION WITH A BUILT-IN RATE TABLE (BASE = JPY).
      * STDIN: ONE REQUEST PER LINE (MAX 40), "END" OR BLANK LINE
      *        TERMINATES.
      *   COL 1-5   FROM CURRENCY (3-LETTER CODE, SPACE PADDED)
      *   COL 6-10  TO CURRENCY
      *   COL 11-19 AMOUNT 9(7)V99
      *   COL 20    R=ROUND (DEFAULT) T=TRUNCATE
      * RESULT IS KEPT TO THE MINOR UNIT OF THE TARGET CURRENCY
      * (JPY/KRW 0 DECIMALS, BHD 3 DECIMALS, OTHERS 2).
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-RATE-VALUES.
           05  FILLER           PIC X(12) VALUE "JPY000100000".
           05  FILLER           PIC X(12) VALUE "USD014925002".
           05  FILLER           PIC X(12) VALUE "EUR016233502".
           05  FILLER           PIC X(12) VALUE "GBP018912752".
           05  FILLER           PIC X(12) VALUE "KRW000011050".
           05  FILLER           PIC X(12) VALUE "BHD039601003".
           05  FILLER           PIC X(12) VALUE "CNY002056302".
       01  WS-RATE-TABLE REDEFINES WS-RATE-VALUES.
           05  RT-ENTRY OCCURS 7 TIMES.
               10  RT-CODE      PIC X(3).
               10  RT-RATE      PIC 9(4)V9(4).
               10  RT-DEC       PIC 9.
       01  WS-LINE.
           05  IN-FROM          PIC X(5).
           05  IN-TO            PIC X(5).
           05  IN-AMT-X         PIC X(9).
           05  IN-AMT REDEFINES IN-AMT-X PIC 9(7)V99.
           05  IN-MODE          PIC X.
               88  MODE-ROUND       VALUE "R" " ".
               88  MODE-TRUNC       VALUE "T".
           05  FILLER           PIC X(10).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-OVF-SW            PIC X.
           88  CONV-OVERFLOW        VALUE "Y".
       01  WS-REQ-NO            PIC 99 VALUE 0.
       01  WS-ERRORS            PIC 99 VALUE 0.
       01  WS-I                 PIC 9.
       01  WS-F                 PIC 9.
       01  WS-T                 PIC 9.
       01  WS-JPY               PIC 9(11)V9(4) COMP-3.
       01  WS-R0                PIC 9(9)       COMP-3.
       01  WS-R2                PIC 9(9)V99    COMP-3.
       01  WS-R3                PIC 9(9)V999   COMP-3.
       01  WS-FEE               PIC 9(7)V999   COMP-3.
       01  WS-CROSS             PIC 9(5)V9(6)  COMP-3.
       01  WS-TOTAL-JPY         PIC 9(11)      COMP-3 VALUE 0.
       01  ED-R0                PIC ZZZ,ZZZ,ZZ9.
       01  ED-R2                PIC ZZZ,ZZZ,ZZ9.99.
       01  ED-R3                PIC ZZZ,ZZZ,ZZ9.999.
       01  ED-AMT               PIC Z,ZZZ,ZZ9.99.
       01  ED-CROSS             PIC ZZ,ZZ9.999999.
       01  ED-FEE               PIC Z,ZZZ,ZZ9.999.
       01  ED-TOTAL             PIC ZZ,ZZZ,ZZZ,ZZ9.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-REQ-NO >= 40
               ADD 1 TO WS-REQ-NO
               PERFORM 2000-CONVERT
               PERFORM 1000-READ-LINE
           END-PERFORM
           MOVE WS-TOTAL-JPY TO ED-TOTAL
           DISPLAY "REQUESTS " WS-REQ-NO " ERRORS " WS-ERRORS
                   " TOTAL JPY VALUE " ED-TOTAL
           IF WS-ERRORS > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       1000-READ-LINE.
           MOVE SPACES TO WS-LINE
           ACCEPT WS-LINE
           IF WS-LINE = SPACES OR WS-LINE (1:3) = "END"
               SET END-OF-INPUT TO TRUE
           END-IF.
       2000-CONVERT.
           INSPECT WS-LINE (1:10)
               CONVERTING "abcdefghijklmnopqrstuvwxyz"
                       TO "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
           MOVE 0 TO WS-F WS-T
      *    5-BYTE INPUT CODE AGAINST 3-BYTE TABLE CODE: THE TABLE CODE
      *    IS SPACE-PADDED, SO "USD  " MATCHES BUT "USDX " DOES NOT.
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 7
               IF IN-FROM = RT-CODE (WS-I)
                   MOVE WS-I TO WS-F
               END-IF
               IF IN-TO = RT-CODE (WS-I)
                   MOVE WS-I TO WS-T
               END-IF
           END-PERFORM
           EVALUATE TRUE
               WHEN WS-F = 0
                   DISPLAY WS-REQ-NO " ERROR: UNKNOWN CURRENCY ["
                           IN-FROM "]"
                   ADD 1 TO WS-ERRORS
               WHEN WS-T = 0
                   DISPLAY WS-REQ-NO " ERROR: UNKNOWN CURRENCY ["
                           IN-TO "]"
                   ADD 1 TO WS-ERRORS
               WHEN IN-AMT-X IS NOT NUMERIC
                   DISPLAY WS-REQ-NO " ERROR: AMOUNT NOT NUMERIC"
                   ADD 1 TO WS-ERRORS
               WHEN NOT (MODE-ROUND OR MODE-TRUNC)
                   DISPLAY WS-REQ-NO " ERROR: MODE MUST BE R OR T"
                   ADD 1 TO WS-ERRORS
               WHEN WS-F = WS-T
                   DISPLAY WS-REQ-NO " " RT-CODE (WS-F)
                           " NO CONVERSION NEEDED"
               WHEN OTHER
                   PERFORM 3000-CALCULATE
           END-EVALUATE.
       3000-CALCULATE.
           MOVE "N" TO WS-OVF-SW
           COMPUTE WS-JPY = IN-AMT * RT-RATE (WS-F)
           EVALUATE RT-DEC (WS-T) ALSO TRUE
               WHEN 0 ALSO MODE-ROUND
                   COMPUTE WS-R0 ROUNDED = WS-JPY / RT-RATE (WS-T)
                       ON SIZE ERROR SET CONV-OVERFLOW TO TRUE
                   END-COMPUTE
                   MOVE WS-R0 TO WS-R3
               WHEN 0 ALSO MODE-TRUNC
                   COMPUTE WS-R0 = WS-JPY / RT-RATE (WS-T)
                       ON SIZE ERROR SET CONV-OVERFLOW TO TRUE
                   END-COMPUTE
                   MOVE WS-R0 TO WS-R3
               WHEN 2 ALSO MODE-ROUND
                   COMPUTE WS-R2 ROUNDED = WS-JPY / RT-RATE (WS-T)
                       ON SIZE ERROR SET CONV-OVERFLOW TO TRUE
                   END-COMPUTE
                   MOVE WS-R2 TO WS-R3
               WHEN 2 ALSO MODE-TRUNC
                   COMPUTE WS-R2 = WS-JPY / RT-RATE (WS-T)
                       ON SIZE ERROR SET CONV-OVERFLOW TO TRUE
                   END-COMPUTE
                   MOVE WS-R2 TO WS-R3
               WHEN 3 ALSO MODE-ROUND
                   COMPUTE WS-R3 ROUNDED = WS-JPY / RT-RATE (WS-T)
                       ON SIZE ERROR SET CONV-OVERFLOW TO TRUE
                   END-COMPUTE
               WHEN OTHER
                   COMPUTE WS-R3 = WS-JPY / RT-RATE (WS-T)
                       ON SIZE ERROR SET CONV-OVERFLOW TO TRUE
                   END-COMPUTE
           END-EVALUATE
           IF CONV-OVERFLOW
               DISPLAY WS-REQ-NO " ERROR: RESULT TOO LARGE FOR "
                       RT-CODE (WS-T)
               ADD 1 TO WS-ERRORS
           ELSE
               PERFORM 4000-REPORT
           END-IF.
       4000-REPORT.
           MOVE IN-AMT TO ED-AMT
           COMPUTE WS-CROSS ROUNDED = RT-RATE (WS-F) / RT-RATE (WS-T)
           MOVE WS-CROSS TO ED-CROSS
      *    FEE 0.15 PERCENT; THE QUOTIENT KEEPS ITS DECIMALS BEFORE
      *    THE MULTIPLICATION (NO INTEGER DIVISION).
           COMPUTE WS-FEE ROUNDED = WS-R3 / 10000 * 15
           MOVE WS-FEE TO ED-FEE
           EVALUATE RT-DEC (WS-T)
               WHEN 0
                   MOVE WS-R3 TO ED-R0
                   DISPLAY WS-REQ-NO " " RT-CODE (WS-F) ED-AMT " = "
                           RT-CODE (WS-T) " " ED-R0 " " IN-MODE
               WHEN 3
                   MOVE WS-R3 TO ED-R3
                   DISPLAY WS-REQ-NO " " RT-CODE (WS-F) ED-AMT " = "
                           RT-CODE (WS-T) " " ED-R3 " " IN-MODE
               WHEN OTHER
                   MOVE WS-R3 TO ED-R2
                   DISPLAY WS-REQ-NO " " RT-CODE (WS-F) ED-AMT " = "
                           RT-CODE (WS-T) " " ED-R2 " " IN-MODE
           END-EVALUATE
           DISPLAY "   CROSS RATE " ED-CROSS " FEE " ED-FEE
      *    JPY VALUE IS TRUNCATED TO WHOLE YEN WHEN ACCUMULATED.
           ADD WS-JPY TO WS-TOTAL-JPY.
