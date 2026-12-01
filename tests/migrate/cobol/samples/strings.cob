       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRINGS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  W-FIRST        PIC X(10) VALUE "JOHN".
       01  W-LAST         PIC X(10) VALUE "SMITH".
       01  W-FULL         PIC X(30).
       01  W-SHORT        PIC X(5).
       01  W-PTR          PIC 9(3) VALUE 1.
       01  W-LINE         PIC X(40) VALUE "A,B;;C  D,E".
       01  W-F1           PIC X(5).
       01  W-F2           PIC X(5).
       01  W-F3           PIC X(5).
       01  W-D1           PIC X(2).
       01  W-D2           PIC X(2).
       01  W-C1           PIC 9(2).
       01  W-C2           PIC 9(2).
       01  W-TALLY        PIC 9(3) VALUE 0.
       01  W-CNT1         PIC 9(3) VALUE 0.
       01  W-CNT2         PIC 9(3) VALUE 0.
       01  W-TEXT         PIC X(20) VALUE "  HELLO WORLD 00123".
       01  W-NUM          PIC 9(5) VALUE 42.
       01  W-GRP.
           05  W-G1       PIC X(3) VALUE "ABC".
           05  W-G2       PIC 9(3) VALUE 123.
       01  W-TBL.
           05  W-EL       PIC X(4) OCCURS 3 TIMES.
       01  I              PIC 9 VALUE 2.
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE SPACES TO W-FULL.
           STRING W-FIRST DELIMITED BY SPACE
                  " " DELIMITED BY SIZE
                  W-LAST DELIMITED BY SPACES
               INTO W-FULL.
           STRING W-FIRST W-LAST DELIMITED BY " " "!" "?"
               INTO W-FULL WITH POINTER W-PTR
               ON OVERFLOW DISPLAY "OVERFLOW"
               NOT ON OVERFLOW DISPLAY "FITS"
           END-STRING.
           STRING "ABCDEFGH" DELIMITED SIZE INTO W-SHORT
               OVERFLOW DISPLAY "SHORT OVERFLOW".
           STRING W-G1 W-NUM INTO W-FULL POINTER W-PTR.
           UNSTRING W-LINE DELIMITED BY "," INTO W-F1 W-F2.
           UNSTRING W-LINE DELIMITED BY "," OR ALL ";" OR ALL SPACE
               INTO W-F1 DELIMITER IN W-D1 COUNT IN W-C1
                    W-F2 DELIMITER W-D2 COUNT W-C2
                    W-F3
               WITH POINTER W-PTR
               TALLYING IN W-TALLY
               ON OVERFLOW DISPLAY "U-OVERFLOW"
               NOT ON OVERFLOW DISPLAY "U-OK"
           END-UNSTRING.
           UNSTRING W-LINE INTO W-F1 W-F2 W-F3.
           INSPECT W-TEXT TALLYING W-CNT1 FOR ALL "L".
           INSPECT W-TEXT TALLYING W-CNT1 FOR LEADING SPACES
               W-CNT2 FOR CHARACTERS BEFORE INITIAL "W"
               W-CNT2 FOR ALL "O" "0" AFTER INITIAL "H"
                   LEADING " " BEFORE "X" AFTER "A".
           INSPECT W-TEXT REPLACING ALL "L" BY "l".
           INSPECT W-TEXT REPLACING LEADING SPACE BY "*"
               FIRST "O" BY "o" AFTER INITIAL "W"
               ALL "0" BY "#" "1" BY "!" BEFORE INITIAL "3".
           INSPECT W-TEXT REPLACING CHARACTERS BY "." AFTER "3".
           INSPECT W-TEXT TALLYING W-CNT1 FOR ALL "#"
               REPLACING ALL "#" BY "0".
           INSPECT W-TEXT CONVERTING "abcdefghijklmnopqrstuvwxyz"
               TO "ABCDEFGHIJKLMNOPQRSTUVWXYZ".
           INSPECT W-TEXT CONVERTING "HE" TO "he" AFTER INITIAL "*"
               BEFORE INITIAL "W".
           MOVE W-FIRST (1:2) TO W-SHORT.
           MOVE W-FIRST (I:) TO W-SHORT (2:3).
           MOVE W-TEXT (I + 1:I * 2) TO W-EL (I) (1:LENGTH OF W-F1 - 1).
           MOVE W-EL (I) (2:2) TO W-EL (I + 1).
           MOVE W-GRP TO W-SHORT.
           MOVE ALL "AB" TO W-F1.
           MOVE QUOTE TO W-D1.
           MOVE HIGH-VALUES TO W-D2.
           MOVE LOW-VALUES TO W-D2 W-D1.
           MOVE ZEROES TO W-NUM W-F2.
           MOVE "IT""S" TO W-F3.
           MOVE 'SINGLE "Q"' TO W-FULL.
           MOVE FUNCTION UPPER-CASE (W-F3) TO W-F3.
           MOVE FUNCTION LOWER-CASE (W-FIRST) TO W-FIRST.
           MOVE FUNCTION REVERSE (W-LAST) TO W-LAST.
           MOVE FUNCTION TRIM (W-TEXT) TO W-FULL.
           MOVE FUNCTION TRIM (W-TEXT LEADING) TO W-FULL.
           MOVE FUNCTION TRIM (W-TEXT TRAILING) TO W-FULL.
           MOVE FUNCTION LENGTH (W-FULL) TO W-NUM.
           INITIALIZE W-GRP W-NUM.
           INITIALIZE W-TBL.
           DISPLAY "A" "B" W-NUM.
           DISPLAY "NO NEWLINE" WITH NO ADVANCING.
           DISPLAY " STILL" NO ADVANCING END-DISPLAY.
           DISPLAY SPACE.
           DISPLAY "ERR" UPON SYSERR.
           DISPLAY W-FULL UPON CONSOLE.
           DISPLAY FUNCTION UPPER-CASE (W-FIRST) W-PTR W-TALLY
               W-CNT1 W-CNT2 W-F1 W-F2 W-F3 W-C1 W-C2 W-SHORT
               W-EL (1) W-EL (2) W-EL (3) ZERO QUOTE ALL "-".
           STOP RUN.
