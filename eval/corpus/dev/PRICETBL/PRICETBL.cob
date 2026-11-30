       IDENTIFICATION DIVISION.
       PROGRAM-ID. PRICETBL.
      *****************************************************************
      * ORDER PRICING: TIERED PRICE TABLE, CLASS DISCOUNT AND COUPON.
      * STDIN: ONE ORDER LINE PER LINE (MAX 40), "END" OR BLANK LINE
      *        TERMINATES.
      *   COL 1     CUSTOMER CLASS R=RETAIL W=WHOLESALE V=VIP
      *   COL 2-5   ITEM CODE
      *   COL 6-9   QUANTITY 9(4)
      *   COL 10-15 COUPON "CPnnXX": nn = PERCENT 01-30, XX = FIRST
      *             TWO BYTES OF THE ITEM CODE OR "**" FOR ANY ITEM
      *****************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-ITEM-VALUES.
           05  FILLER PIC X(34)
               VALUE "A100000100125000500011000200000975".
           05  FILLER PIC X(34)
               VALUE "B200000100999900100095000100008800".
           05  FILLER PIC X(34)
               VALUE "C300001000004505000000405000000033".
           05  FILLER PIC X(34)
               VALUE "D400000125000000052400000020225000".
           05  FILLER PIC X(34)
               VALUE "E500000100000110000000019999000001".
       01  WS-ITEM-TABLE REDEFINES WS-ITEM-VALUES.
           05  IT-ENTRY OCCURS 5 TIMES.
               10  IT-CODE      PIC X(4).
               10  IT-TIER OCCURS 3 TIMES.
                   15  IT-MIN   PIC 9(4).
                   15  IT-PRICE PIC 9(4)V99.
       01  WS-LINE.
           05  IN-CLASS         PIC X.
               88  CLASS-VALID      VALUE "R" "W" "V".
           05  IN-ITEM          PIC X(4).
           05  IN-QTY-X         PIC X(4).
           05  IN-QTY REDEFINES IN-QTY-X PIC 9(4).
           05  IN-COUPON        PIC X(6).
           05  FILLER           PIC X(9).
       01  WS-EOF-SW            PIC X VALUE "N".
           88  END-OF-INPUT         VALUE "Y".
       01  WS-LINE-NO           PIC 99 VALUE 0.
       01  WS-ERRORS            PIC 99 VALUE 0.
       01  WS-I                 PIC 9.
       01  WS-X                 PIC 9.
       01  WS-T                 PIC 9.
       01  WS-CPN-PCT           PIC 99.
       01  WS-PCT               PIC 99V9.
       01  WS-EXT               PIC 9(7)V99   COMP-3.
       01  WS-DISC              PIC 9(7)V99   COMP-3.
       01  WS-NET               PIC 9(7)V99   COMP-3.
       01  WS-UNIT-NET          PIC 9(4)V9(4) COMP-3.
       01  WS-ORDER-TOTAL       PIC 9(8)V99   COMP-3 VALUE 0.
       01  WS-NOTE              PIC X(16).
       01  ED-PRICE             PIC Z,ZZ9.99.
       01  ED-EXT               PIC $$,$$$,$$9.99.
       01  ED-NET               PIC *,***,**9.99.
       01  ED-PCT               PIC Z9.9.
       01  ED-TOTAL             PIC $$$,$$$,$$9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-LINE
           PERFORM UNTIL END-OF-INPUT OR WS-LINE-NO >= 40
               ADD 1 TO WS-LINE-NO
               PERFORM 2000-PRICE THRU 2999-EXIT
               PERFORM 1000-READ-LINE
           END-PERFORM
           MOVE WS-ORDER-TOTAL TO ED-TOTAL
           DISPLAY "LINES " WS-LINE-NO " ERRORS " WS-ERRORS
                   " ORDER TOTAL " ED-TOTAL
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
       2000-PRICE.
           MOVE SPACES TO WS-NOTE
           IF NOT CLASS-VALID
               DISPLAY WS-LINE-NO " ERROR: BAD CLASS [" IN-CLASS "]"
               GO TO 2900-ERROR
           END-IF
           IF IN-QTY-X IS NOT NUMERIC
               DISPLAY WS-LINE-NO " ERROR: BAD QUANTITY [" IN-QTY-X "]"
               GO TO 2900-ERROR
           END-IF
           MOVE 0 TO WS-X
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 5
               IF IT-CODE (WS-I) = IN-ITEM
                   MOVE WS-I TO WS-X
               END-IF
           END-PERFORM
           IF WS-X = 0
               DISPLAY WS-LINE-NO " ERROR: UNKNOWN ITEM [" IN-ITEM "]"
               GO TO 2900-ERROR
           END-IF.
       2100-TIER.
           PERFORM VARYING WS-T FROM 3 BY -1
                   UNTIL WS-T = 0 OR IN-QTY >= IT-MIN (WS-X, WS-T)
               CONTINUE
           END-PERFORM
           IF WS-T = 0
               DISPLAY WS-LINE-NO " ERROR: " IN-ITEM " MINIMUM ORDER "
                       IT-MIN (WS-X, 1)
               GO TO 2900-ERROR
           END-IF
           MULTIPLY IN-QTY BY IT-PRICE (WS-X, WS-T) GIVING WS-EXT
               ON SIZE ERROR
                   DISPLAY WS-LINE-NO " ERROR: ORDER VALUE TOO LARGE"
                   GO TO 2900-ERROR
           END-MULTIPLY.
       2200-DISCOUNT.
           EVALUATE IN-CLASS ALSO IN-QTY
               WHEN "V" ALSO ANY
                   MOVE 15 TO WS-PCT
               WHEN "W" ALSO 1 THRU 99
                   MOVE 5 TO WS-PCT
               WHEN "W" ALSO 100 THRU 999
                   MOVE 8.5 TO WS-PCT
               WHEN "W" ALSO 1000 THRU 9999
                   MOVE 12.5 TO WS-PCT
               WHEN "R" ALSO 500 THRU 9999
                   MOVE 2.5 TO WS-PCT
               WHEN OTHER
                   MOVE 0 TO WS-PCT
           END-EVALUATE
           IF IN-COUPON = SPACES
               GO TO 2400-NET
           END-IF.
       2300-COUPON.
           IF IN-COUPON (1:2) NOT = "CP"
              OR IN-COUPON (3:2) IS NOT NUMERIC
               MOVE "COUPON INVALID" TO WS-NOTE
               GO TO 2400-NET
           END-IF
           MOVE IN-COUPON (3:2) TO WS-CPN-PCT
           IF WS-CPN-PCT < 1 OR WS-CPN-PCT > 30
               MOVE "COUPON RANGE" TO WS-NOTE
               GO TO 2400-NET
           END-IF
           IF IN-COUPON (5:2) NOT = "**"
              AND IN-COUPON (5:2) NOT = IN-ITEM (1:2)
               MOVE "COUPON MISMATCH" TO WS-NOTE
               GO TO 2400-NET
           END-IF
           ADD WS-CPN-PCT TO WS-PCT
           MOVE "COUPON APPLIED" TO WS-NOTE
           IF WS-PCT > 25
               MOVE 25 TO WS-PCT
               MOVE "DISCOUNT CAPPED" TO WS-NOTE
           END-IF.
       2400-NET.
           COMPUTE WS-DISC ROUNDED = WS-EXT * WS-PCT / 100
           SUBTRACT WS-DISC FROM WS-EXT GIVING WS-NET
      *    SMALL-ORDER HANDLING CHARGE.
           IF WS-NET < 10
               ADD 2.50 TO WS-NET
           END-IF
      *    UNIT NET PRICE: QUOTIENT TRUNCATED TO 4 DECIMAL PLACES.
           COMPUTE WS-UNIT-NET = WS-NET / IN-QTY
           ADD WS-NET TO WS-ORDER-TOTAL
           MOVE IT-PRICE (WS-X, WS-T) TO ED-PRICE
           MOVE WS-EXT TO ED-EXT
           MOVE WS-NET TO ED-NET
           MOVE WS-PCT TO ED-PCT
           DISPLAY WS-LINE-NO " " IN-ITEM " X " IN-QTY " TIER " WS-T
                   " @" ED-PRICE " =" ED-EXT " -" ED-PCT "% NET "
                   ED-NET
           DISPLAY "   UNIT NET " WS-UNIT-NET " " WS-NOTE
           GO TO 2999-EXIT.
       2900-ERROR.
           ADD 1 TO WS-ERRORS.
       2999-EXIT.
           EXIT.
