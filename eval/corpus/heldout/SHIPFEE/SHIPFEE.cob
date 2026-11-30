       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHIPFEE.
      *---------------------------------------------------------------*
      * PARCEL FREIGHT QUOTATION                                      *
      * FEE = ZONE/WEIGHT-BAND TARIFF + SERVICE SURCHARGE + INSURANCE *
      *       + FUEL LEVY, THEN CONSUMPTION TAX.                      *
      * CHARGEABLE WEIGHT IS THE GREATER OF ACTUAL AND VOLUMETRIC.    *
      *---------------------------------------------------------------*
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  ORDER-LINE.
           05  ORD-NO              PIC X(6).
           05  ORD-ZONE            PIC X.
           05  ORD-WEIGHT-X        PIC X(6).
           05  ORD-WEIGHT REDEFINES ORD-WEIGHT-X PIC 9(6).
           05  ORD-DIMS-X          PIC X(9).
           05  ORD-DIMS REDEFINES ORD-DIMS-X.
               10  ORD-DIM         PIC 9(3) OCCURS 3 TIMES.
           05  ORD-SERVICE         PIC X.
               88  SVC-STANDARD        VALUE "S".
               88  SVC-EXPRESS         VALUE "E".
               88  SVC-COOL            VALUE "C".
           05  ORD-INSURED-X       PIC X(7).
           05  ORD-INSURED REDEFINES ORD-INSURED-X PIC 9(7).
           05  FILLER              PIC X(10).
       01  ZONE-LETTERS            PIC X(5) VALUE "ABCDE".
       01  TARIFF-DATA.
           05  FILLER PIC X(30) VALUE "008000100001300017000220003100".
           05  FILLER PIC X(30) VALUE "009000115001500019500250003500".
           05  FILLER PIC X(30) VALUE "011000140001800023500300004200".
           05  FILLER PIC X(30) VALUE "014000175002250029000370005100".
           05  FILLER PIC X(30) VALUE "020000260003400045000580007900".
       01  TARIFF-TABLE REDEFINES TARIFF-DATA.
           05  TARIFF-ZONE OCCURS 5 TIMES.
               10  TARIFF-FEE      PIC 9(5) OCCURS 6 TIMES.
       01  BAND-DATA               PIC X(14) VALUE "02051020305099".
       01  BAND-TABLE REDEFINES BAND-DATA.
           05  BAND-LIMIT          PIC 99 OCCURS 7 TIMES.
       01  WS-SW.
           05  WS-EOF-SW           PIC X VALUE "N".
               88  WS-EOF              VALUE "Y".
       01  WS-N.
           05  WS-LINE-NO          PIC 9(3) VALUE 0.
           05  WS-QUOTED           PIC 9(3) VALUE 0.
           05  WS-REFUSED          PIC 9(3) VALUE 0.
           05  WS-Z                PIC 9(2) VALUE 0.
           05  WS-B                PIC 9(2) VALUE 0.
           05  WS-D                PIC 9(2) VALUE 0.
           05  WS-GIRTH            PIC 9(4) VALUE 0.
           05  WS-VOL-G            PIC 9(8) VALUE 0.
           05  WS-CHG-G            PIC 9(8) VALUE 0.
           05  WS-CHG-KG           PIC 9(5) VALUE 0.
           05  WS-ODD-G            PIC 9(3) VALUE 0.
           05  WS-BASE             PIC 9(5) VALUE 0.
           05  WS-SURCHARGE        PIC 9(5) VALUE 0.
           05  WS-EXCESS           PIC 9(7) VALUE 0.
           05  WS-INS-UNITS        PIC 9(5) VALUE 0.
           05  WS-INS-FEE          PIC 9(6) VALUE 0.
           05  WS-FUEL             PIC 9(5) VALUE 0.
           05  WS-NET              PIC 9(7) VALUE 0.
           05  WS-GROSS            PIC 9(7) VALUE 0.
           05  WS-RUN-TOTAL        PIC 9(8) VALUE 0.
       01  WS-WHY                  PIC X(28) VALUE SPACES.
       01  QUOTE-LINE.
           05  QL-ORDER            PIC X(6).
           05  FILLER              PIC X(3) VALUE " Z-".
           05  QL-ZONE             PIC X.
           05  QL-KG               PIC ZZZZ9.
           05  FILLER              PIC X(3) VALUE "KG ".
           05  QL-VOL-MARK         PIC X.
           05  QL-BASE             PIC ZZ,ZZ9.
           05  QL-SURCHARGE        PIC ZZ,ZZ9.
           05  QL-INS              PIC ZZZ,ZZ9.
           05  QL-FUEL             PIC ZZ,ZZ9.
           05  QL-GROSS            PIC Z,ZZZ,ZZ9.
           05  FILLER              PIC X VALUE SPACE.
           05  QL-SERVICE          PIC X(8) JUSTIFIED RIGHT.
       01  WS-TOTAL-EDIT           PIC ZZ,ZZZ,ZZ9.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "ORDER  ZONE   WT V  BASE SURCH    INS  FUEL"
               "     TOTAL  SERVICE".
           PERFORM NEXT-ORDER THRU NEXT-ORDER-EXIT
               UNTIL WS-EOF OR WS-LINE-NO = 120.
           MOVE WS-RUN-TOTAL TO WS-TOTAL-EDIT.
           DISPLAY "QUOTED " WS-QUOTED " REFUSED " WS-REFUSED
               " VALUE " WS-TOTAL-EDIT.
           IF WS-REFUSED > 0
               MOVE 4 TO RETURN-CODE.
           STOP RUN.
       NEXT-ORDER.
           MOVE SPACES TO ORDER-LINE.
           ACCEPT ORDER-LINE.
           IF ORDER-LINE = SPACES OR ORD-NO = "//"
               MOVE "Y" TO WS-EOF-SW
               GO TO NEXT-ORDER-EXIT.
           ADD 1 TO WS-LINE-NO.
           INSPECT ORD-ZONE CONVERTING "abcde" TO "ABCDE".
           INSPECT ORD-SERVICE CONVERTING "sec" TO "SEC".
           IF ORD-WEIGHT-X NOT NUMERIC OR ORD-DIMS-X NOT NUMERIC
               MOVE "WEIGHT OR SIZE NOT NUMERIC" TO WS-WHY
               GO TO REFUSE-ORDER.
           IF ORD-INSURED-X = SPACES
               MOVE ZEROS TO ORD-INSURED-X.
           IF ORD-INSURED-X NOT NUMERIC
               MOVE "INSURED VALUE NOT NUMERIC" TO WS-WHY
               GO TO REFUSE-ORDER.
           MOVE ZERO TO WS-Z.
           INSPECT ZONE-LETTERS TALLYING WS-Z
               FOR CHARACTERS BEFORE INITIAL ORD-ZONE.
           IF WS-Z > 4
               MOVE "UNKNOWN ZONE" TO WS-WHY
               GO TO REFUSE-ORDER.
           ADD 1 TO WS-Z.
           IF ORD-WEIGHT = ZERO
               MOVE "ZERO WEIGHT" TO WS-WHY
               GO TO REFUSE-ORDER.
           MOVE ZERO TO WS-GIRTH.
           PERFORM VARYING WS-D FROM 1 BY 1 UNTIL WS-D > 3
               IF ORD-DIM (WS-D) = ZERO
                   MOVE "ZERO DIMENSION" TO WS-WHY
               END-IF
               ADD ORD-DIM (WS-D) TO WS-GIRTH
           END-PERFORM.
           IF WS-WHY NOT = SPACES
               GO TO REFUSE-ORDER.
           IF WS-GIRTH > 260
               MOVE "OVERSIZE (L+W+H OVER 260)" TO WS-WHY
               GO TO REFUSE-ORDER.
      *    VOLUMETRIC WEIGHT: 5000 CUBIC CM PER KG, HELD IN GRAMS
           COMPUTE WS-VOL-G =
               ORD-DIM (1) * ORD-DIM (2) * ORD-DIM (3) / 5.
           IF WS-VOL-G > ORD-WEIGHT
               MOVE WS-VOL-G TO WS-CHG-G
               MOVE "V" TO QL-VOL-MARK
           ELSE
               MOVE ORD-WEIGHT TO WS-CHG-G
               MOVE SPACE TO QL-VOL-MARK.
           DIVIDE WS-CHG-G BY 1000 GIVING WS-CHG-KG REMAINDER WS-ODD-G.
           IF WS-ODD-G > 0
               ADD 1 TO WS-CHG-KG.
           IF WS-CHG-KG > 50
               MOVE "OVER 50 KG CHARGEABLE" TO WS-WHY
               GO TO REFUSE-ORDER.
           PERFORM VARYING WS-B FROM 1 BY 1
               UNTIL WS-B > 6 OR WS-CHG-KG NOT > BAND-LIMIT (WS-B)
               CONTINUE
           END-PERFORM.
           MOVE TARIFF-FEE (WS-Z, WS-B) TO WS-BASE.
       SERVICE-RULES.
           MOVE ZERO TO WS-SURCHARGE.
           EVALUATE TRUE ALSO WS-B
               WHEN SVC-STANDARD ALSO ANY
                   MOVE "STANDARD" TO QL-SERVICE
               WHEN SVC-EXPRESS ALSO ANY
                   IF ORD-ZONE = "E"
                       MOVE "NO EXPRESS TO ZONE E" TO WS-WHY
                       GO TO REFUSE-ORDER
                   END-IF
                   COMPUTE WS-SURCHARGE ROUNDED = WS-BASE * 0.275
                   MOVE "EXPRESS" TO QL-SERVICE
               WHEN SVC-COOL ALSO 1 THRU 2
                   MOVE 220 TO WS-SURCHARGE
                   MOVE "COOL" TO QL-SERVICE
               WHEN SVC-COOL ALSO 3 THRU 4
                   MOVE 440 TO WS-SURCHARGE
                   MOVE "COOL" TO QL-SERVICE
               WHEN SVC-COOL ALSO ANY
                   MOVE "COOL LIMITED TO 20 KG" TO WS-WHY
                   GO TO REFUSE-ORDER
               WHEN OTHER
                   MOVE "UNKNOWN SERVICE" TO WS-WHY
                   GO TO REFUSE-ORDER
           END-EVALUATE.
      *    INSURANCE: 0.4 PERCENT OF VALUE OVER 300,000 IN 10 YEN STEPS
           MOVE ZERO TO WS-INS-FEE.
           IF ORD-INSURED > 300000
               COMPUTE WS-EXCESS = ORD-INSURED - 300000
               COMPUTE WS-INS-UNITS = WS-EXCESS * 0.004 / 10
               COMPUTE WS-INS-FEE = WS-INS-UNITS * 10.
           COMPUTE WS-FUEL = (WS-BASE + WS-SURCHARGE) * 0.035.
           COMPUTE WS-NET =
               WS-BASE + WS-SURCHARGE + WS-INS-FEE + WS-FUEL.
           COMPUTE WS-GROSS ROUNDED = WS-NET * 1.10.
           MOVE ORD-NO TO QL-ORDER.
           MOVE ORD-ZONE TO QL-ZONE.
           MOVE WS-CHG-KG TO QL-KG.
           MOVE WS-BASE TO QL-BASE.
           MOVE WS-SURCHARGE TO QL-SURCHARGE.
           MOVE WS-INS-FEE TO QL-INS.
           MOVE WS-FUEL TO QL-FUEL.
           MOVE WS-GROSS TO QL-GROSS.
           DISPLAY QUOTE-LINE.
           ADD 1 TO WS-QUOTED.
           ADD WS-GROSS TO WS-RUN-TOTAL.
           GO TO NEXT-ORDER-EXIT.
       REFUSE-ORDER.
           DISPLAY ORD-NO " REFUSED: " WS-WHY.
           MOVE SPACES TO WS-WHY.
           ADD 1 TO WS-REFUSED.
       NEXT-ORDER-EXIT.
           EXIT.
