       IDENTIFICATION DIVISION.
       PROGRAM-ID. TIMECARD.
      *****************************************************************
      * WEEKLY TIME CARD AND OVERTIME CALCULATION                     *
      *   E-LINE : E + EMPLOYEE(5) + HOURLY RATE(4)                   *
      *   D-LINE : D + DAY(3) + IN(HHMM) + OUT(HHMM) + BREAK(3) + H   *
      * CLOCK-IN IS ROUNDED UP AND CLOCK-OUT DOWN TO 15 MINUTES.      *
      * OVER 8 HOURS A DAY OR 40 REGULAR HOURS A WEEK IS OVERTIME.    *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  CARD-LINE.
           05  CARD-TYPE           PIC X.
           05  CARD-BODY           PIC X(29).
           05  EMP-BODY REDEFINES CARD-BODY.
               10  EMP-ID          PIC X(5).
               10  EMP-RATE-X      PIC X(4).
               10  EMP-RATE REDEFINES EMP-RATE-X PIC 9(4).
               10  FILLER          PIC X(20).
           05  DAY-BODY REDEFINES CARD-BODY.
               10  DAY-NAME        PIC X(3).
               10  DAY-IN-X        PIC X(4).
               10  DAY-IN REDEFINES DAY-IN-X PIC 9(4).
               10  DAY-OUT-X       PIC X(4).
               10  DAY-OUT REDEFINES DAY-OUT-X PIC 9(4).
               10  DAY-BREAK-X     PIC X(3).
               10  DAY-BREAK REDEFINES DAY-BREAK-X PIC 9(3).
               10  DAY-FLAG        PIC X.
                   88  DAY-HOLIDAY     VALUE "H".
               10  FILLER          PIC X(14).
       01  DAY-NAMES-DATA          PIC X(21)
                                   VALUE "MONTUEWEDTHUFRISATSUN".
       01  DAY-NAMES REDEFINES DAY-NAMES-DATA.
           05  DAY-ABBR            PIC X(3) OCCURS 7 TIMES.
       01  WEEK-TABLE.
           05  WEEK-DAY OCCURS 8 TIMES.
               10  WD-USED         PIC X.
               10  WD-WORKED       PIC 9(4).
       01  WS-STATE.
           05  WS-END-SW           PIC X VALUE "N".
               88  ALL-DONE            VALUE "Y".
           05  WS-OPEN-SW          PIC X VALUE "N".
               88  EMPLOYEE-OPEN       VALUE "Y".
           05  WS-CUR-EMP          PIC X(5) VALUE SPACES.
           05  WS-CUR-RATE         PIC 9(4) VALUE 0.
           05  WS-LINES            PIC 9(3) VALUE 0.
           05  WS-ERRORS           PIC 9(3) VALUE 0.
           05  WS-EMP-COUNT        PIC 9(3) VALUE 0.
       01  WS-DAY-WORK.
           05  WS-DX               PIC 9 VALUE 0.
           05  WS-HH               PIC 99 VALUE 0.
           05  WS-MM               PIC 99 VALUE 0.
           05  WS-Q                PIC 9(4) VALUE 0.
           05  WS-R                PIC 99 VALUE 0.
           05  WS-IN-MIN           PIC 9(4) VALUE 0.
           05  WS-OUT-MIN          PIC 9(4) VALUE 0.
           05  WS-SPAN             PIC 9(4) VALUE 0.
           05  WS-BREAK            PIC 9(3) VALUE 0.
           05  WS-WORKED           PIC 9(4) VALUE 0.
           05  WS-NOTE             PIC X(16) VALUE SPACES.
       01  WS-WEEK-WORK.
           05  WS-REG-MIN          PIC 9(5) VALUE 0.
           05  WS-OT-MIN           PIC 9(5) VALUE 0.
           05  WS-HOL-MIN          PIC 9(5) VALUE 0.
           05  WS-DAYS             PIC 9 VALUE 0.
           05  WS-HOURS-T          PIC 9(3)V99 VALUE 0.
           05  WS-HOURS-R          PIC 9(3)V99 VALUE 0.
           05  WS-REG-PAY          PIC 9(7) VALUE 0.
           05  WS-OT-PAY           PIC 9(7) VALUE 0.
           05  WS-HOL-PAY          PIC 9(7) VALUE 0.
           05  WS-GROSS            PIC 9(7) VALUE 0.
       01  WS-TIME-ED.
           05  TE-HH               PIC Z9.
           05  FILLER              PIC X VALUE ":".
           05  TE-MM               PIC 99.
       01  WS-TIME-ED-2            PIC X(5).
       01  WS-HOURS-ED             PIC ZZ9.99.
       01  WS-HOURS-ED-2           PIC ZZ9.99.
       01  WS-PAY-ED               PIC Z,ZZZ,ZZ9.
       PROCEDURE DIVISION.
       0000-CONTROL.
           PERFORM 1000-CARD THRU 1000-EXIT
               UNTIL ALL-DONE OR WS-LINES >= 150.
           IF EMPLOYEE-OPEN
               PERFORM 5000-WEEK-SUMMARY THRU 5000-EXIT.
           DISPLAY "EMPLOYEES " WS-EMP-COUNT " CARDS " WS-LINES
               " ERRORS " WS-ERRORS.
           IF WS-ERRORS > 0
               MOVE 4 TO RETURN-CODE.
           STOP RUN.
       1000-CARD.
           MOVE SPACES TO CARD-LINE.
           ACCEPT CARD-LINE.
           IF CARD-LINE = SPACES OR CARD-LINE (1:3) = "END"
               MOVE "Y" TO WS-END-SW
               GO TO 1000-EXIT.
           ADD 1 TO WS-LINES.
           EVALUATE CARD-TYPE
               WHEN "E"
                   PERFORM 2000-EMPLOYEE THRU 2000-EXIT
               WHEN "D"
                   PERFORM 3000-DAY THRU 3000-EXIT
               WHEN OTHER
                   DISPLAY "CARD " WS-LINES ": UNKNOWN CARD TYPE"
                   ADD 1 TO WS-ERRORS
           END-EVALUATE.
       1000-EXIT.
           EXIT.
       2000-EMPLOYEE.
           IF EMPLOYEE-OPEN
               PERFORM 5000-WEEK-SUMMARY THRU 5000-EXIT.
           MOVE "N" TO WS-OPEN-SW.
           IF EMP-RATE-X NOT NUMERIC
               DISPLAY "CARD " WS-LINES ": RATE NOT NUMERIC FOR "
                   EMP-ID
               ADD 1 TO WS-ERRORS
               GO TO 2000-EXIT.
           IF EMP-RATE < 900
               DISPLAY "CARD " WS-LINES ": RATE BELOW MINIMUM FOR "
                   EMP-ID
               ADD 1 TO WS-ERRORS
               GO TO 2000-EXIT.
           MOVE "Y" TO WS-OPEN-SW.
           MOVE EMP-ID TO WS-CUR-EMP.
           MOVE EMP-RATE TO WS-CUR-RATE.
           ADD 1 TO WS-EMP-COUNT.
           INITIALIZE WS-WEEK-WORK.
           PERFORM VARYING WS-DX FROM 1 BY 1 UNTIL WS-DX > 7
               MOVE "N" TO WD-USED (WS-DX)
               MOVE ZERO TO WD-WORKED (WS-DX)
           END-PERFORM.
           DISPLAY "EMPLOYEE " WS-CUR-EMP " RATE " WS-CUR-RATE.
       2000-EXIT.
           EXIT.
       3000-DAY.
           IF NOT EMPLOYEE-OPEN
               DISPLAY "CARD " WS-LINES ": NO EMPLOYEE FOR DAY CARD"
               GO TO 3000-ERROR.
           PERFORM VARYING WS-DX FROM 1 BY 1
               UNTIL WS-DX > 7 OR DAY-ABBR (WS-DX) = DAY-NAME
               CONTINUE
           END-PERFORM.
           IF WS-DX > 7
               DISPLAY "CARD " WS-LINES ": BAD DAY [" DAY-NAME "]"
               GO TO 3000-ERROR.
           IF WD-USED (WS-DX) = "Y"
               DISPLAY "CARD " WS-LINES ": DUPLICATE " DAY-NAME
               GO TO 3000-ERROR.
           IF DAY-BREAK-X = SPACES
               MOVE ZEROS TO DAY-BREAK-X.
           IF DAY-IN-X NOT NUMERIC OR DAY-OUT-X NOT NUMERIC
              OR DAY-BREAK-X NOT NUMERIC
               DISPLAY "CARD " WS-LINES ": TIME NOT NUMERIC"
               GO TO 3000-ERROR.
           DIVIDE DAY-IN BY 100 GIVING WS-HH REMAINDER WS-MM.
           IF WS-HH > 23 OR WS-MM > 59
               DISPLAY "CARD " WS-LINES ": BAD CLOCK-IN " DAY-IN-X
               GO TO 3000-ERROR.
           COMPUTE WS-IN-MIN = WS-HH * 60 + WS-MM.
           DIVIDE DAY-OUT BY 100 GIVING WS-HH REMAINDER WS-MM.
           IF WS-HH > 23 OR WS-MM > 59
               DISPLAY "CARD " WS-LINES ": BAD CLOCK-OUT " DAY-OUT-X
               GO TO 3000-ERROR.
           COMPUTE WS-OUT-MIN = WS-HH * 60 + WS-MM.
           MOVE SPACES TO WS-NOTE.
      *    QUARTER-HOUR ROUNDING, ALWAYS IN THE COMPANY'S FAVOUR
           DIVIDE WS-IN-MIN BY 15 GIVING WS-Q REMAINDER WS-R.
           IF WS-R > 0
               COMPUTE WS-IN-MIN = (WS-Q + 1) * 15.
           DIVIDE WS-OUT-MIN BY 15 GIVING WS-Q REMAINDER WS-R.
           COMPUTE WS-OUT-MIN = WS-Q * 15.
           IF WS-OUT-MIN NOT > WS-IN-MIN
               ADD 1440 TO WS-OUT-MIN
               MOVE "OVERNIGHT" TO WS-NOTE.
           COMPUTE WS-SPAN = WS-OUT-MIN - WS-IN-MIN.
           MOVE DAY-BREAK TO WS-BREAK.
           IF WS-BREAK > WS-SPAN
               DISPLAY "CARD " WS-LINES ": BREAK EXCEEDS SHIFT"
               GO TO 3000-ERROR.
           IF WS-SPAN > 480 AND WS-BREAK < 60
               MOVE 60 TO WS-BREAK
               MOVE "BREAK SET TO 60" TO WS-NOTE
           ELSE
               IF WS-SPAN > 360 AND WS-BREAK < 45
                   MOVE 45 TO WS-BREAK
                   MOVE "BREAK SET TO 45" TO WS-NOTE.
           COMPUTE WS-WORKED = WS-SPAN - WS-BREAK.
           IF WS-WORKED > 960
               DISPLAY "CARD " WS-LINES ": SHIFT OVER 16 HOURS"
               GO TO 3000-ERROR.
       3300-POST-DAY.
           MOVE "Y" TO WD-USED (WS-DX).
           MOVE WS-WORKED TO WD-WORKED (WS-DX).
           ADD 1 TO WS-DAYS.
           IF DAY-HOLIDAY OR DAY-NAME = "SUN"
               ADD WS-WORKED TO WS-HOL-MIN
           ELSE
               IF WS-WORKED > 480
                   ADD 480 TO WS-REG-MIN
                   COMPUTE WS-OT-MIN = WS-OT-MIN + WS-WORKED - 480
               ELSE
                   ADD WS-WORKED TO WS-REG-MIN.
           DIVIDE WS-IN-MIN BY 60 GIVING TE-HH REMAINDER TE-MM.
           MOVE WS-TIME-ED TO WS-TIME-ED-2.
           DIVIDE WS-WORKED BY 60 GIVING TE-HH REMAINDER TE-MM.
           DISPLAY "  " DAY-NAME " IN " WS-TIME-ED-2 " WORKED "
               WS-TIME-ED " " DAY-FLAG " " WS-NOTE.
           GO TO 3000-EXIT.
       3000-ERROR.
           ADD 1 TO WS-ERRORS.
       3000-EXIT.
           EXIT.
       5000-WEEK-SUMMARY.
           IF WS-DAYS = 0
               DISPLAY "  NO DAYS WORKED FOR " WS-CUR-EMP
               GO TO 5000-EXIT.
           IF WS-REG-MIN > 2400
               COMPUTE WS-OT-MIN = WS-OT-MIN + WS-REG-MIN - 2400
               MOVE 2400 TO WS-REG-MIN
               DISPLAY "  WEEKLY 40 HOUR LIMIT APPLIED".
      *    AVERAGE HOURS PER DAY WORKED, CUT AND ROUNDED
           COMPUTE WS-HOURS-T =
               (WS-REG-MIN + WS-OT-MIN + WS-HOL-MIN) / 60 / WS-DAYS.
           COMPUTE WS-HOURS-R ROUNDED =
               (WS-REG-MIN + WS-OT-MIN + WS-HOL-MIN) / 60 / WS-DAYS.
           COMPUTE WS-REG-PAY ROUNDED = WS-REG-MIN * WS-CUR-RATE / 60.
           COMPUTE WS-OT-PAY ROUNDED =
               WS-OT-MIN * WS-CUR-RATE * 1.25 / 60.
           COMPUTE WS-HOL-PAY ROUNDED =
               WS-HOL-MIN * WS-CUR-RATE * 1.35 / 60.
           COMPUTE WS-GROSS = WS-REG-PAY + WS-OT-PAY + WS-HOL-PAY.
           MOVE WS-HOURS-T TO WS-HOURS-ED.
           MOVE WS-HOURS-R TO WS-HOURS-ED-2.
           DISPLAY "  DAYS " WS-DAYS " AVG HOURS " WS-HOURS-ED
               " (ROUNDED " WS-HOURS-ED-2 ")".
           DISPLAY "  MINUTES REG " WS-REG-MIN " OT " WS-OT-MIN
               " HOL " WS-HOL-MIN.
           MOVE WS-REG-PAY TO WS-PAY-ED.
           DISPLAY "  REGULAR PAY  " WS-PAY-ED.
           MOVE WS-OT-PAY TO WS-PAY-ED.
           DISPLAY "  OVERTIME PAY " WS-PAY-ED.
           MOVE WS-HOL-PAY TO WS-PAY-ED.
           DISPLAY "  HOLIDAY PAY  " WS-PAY-ED.
           MOVE WS-GROSS TO WS-PAY-ED.
           DISPLAY "  GROSS PAY    " WS-PAY-ED.
       5000-EXIT.
           EXIT.
