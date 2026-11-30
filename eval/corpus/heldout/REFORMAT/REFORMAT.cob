       IDENTIFICATION DIVISION.
       PROGRAM-ID. REFORMAT.
      *****************************************************************
      * CUSTOMER MASTER CONVERSION                                    *
      *   CUSTIN.DAT  : COMMA SEPARATED EXTRACT FROM THE BRANCH SYSTEM*
      *                 ID,NAME,PREFECTURE,POSTAL,BALANCE,STATUS      *
      *   CUSTOUT.DAT : FIXED LAYOUT FOR THE HOST LOAD + TRAILER      *
      * NAMES ARE SHIFT-JIS; THE HOST NAME FIELD HOLDS 12 BYTES ONLY. *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT CUST-IN ASSIGN TO "CUSTIN.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-IN-STATUS.
           SELECT CUST-OUT ASSIGN TO "CUSTOUT.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-OUT-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  CUST-IN.
       01  IN-REC                  PIC X(80).
       FD  CUST-OUT.
       01  OUT-REC                 PIC X(46).
       WORKING-STORAGE SECTION.
       01  WS-IN-STATUS            PIC XX.
       01  WS-OUT-STATUS           PIC XX.
       01  WS-EOF-FLAG             PIC X VALUE "N".
           88  AT-EOF                  VALUE "Y".
       01  WS-REJECT-FLAG          PIC X VALUE "N".
           88  REC-REJECTED            VALUE "Y".
       01  WS-COUNTERS.
           05  WS-LINE-NO          PIC 9(4) VALUE 0.
           05  WS-WRITTEN          PIC 9(6) VALUE 0.
           05  WS-REJECTED         PIC 9(4) VALUE 0.
           05  WS-SKIPPED          PIC 9(4) VALUE 0.
           05  WS-TRUNCATED        PIC 9(4) VALUE 0.
       01  WS-SPLIT.
           05  F-ID                PIC X(8).
           05  F-NAME              PIC X(24).
           05  F-PREF              PIC X(4).
           05  F-POSTAL            PIC X(10).
           05  F-BAL               PIC X(12).
           05  F-STATUS            PIC X(4).
           05  F-EXTRA             PIC X(10).
       01  WS-WORK.
           05  WS-FIELD-CNT        PIC 99 VALUE 0.
           05  WS-LEN              PIC 99 VALUE 0.
           05  WS-HYPHENS          PIC 99 VALUE 0.
           05  WS-ID-RJ            PIC X(6) JUSTIFIED RIGHT.
           05  WS-PREF-N           PIC 99 VALUE 0.
           05  WS-POST-1           PIC X(5).
           05  WS-POST-2           PIC X(5).
           05  WS-BAL-RJ           PIC X(9) JUSTIFIED RIGHT.
           05  WS-BAL-UNSIGNED REDEFINES WS-BAL-RJ PIC 9(9).
           05  WS-BAL-START        PIC 99 VALUE 0.
           05  WS-REASON           PIC X(22) VALUE SPACES.
       01  WS-HASH-TOTAL           PIC S9(11) VALUE 0.
       01  HOST-RECORD.
           05  HR-ID               PIC 9(6).
           05  HR-NAME             PIC X(12).
           05  HR-REGION           PIC X(8).
           05  HR-POSTAL           PIC X(8).
           05  HR-BALANCE          PIC S9(9) SIGN IS TRAILING SEPARATE.
           05  HR-STATUS           PIC X.
               88  HR-ACTIVE           VALUE "A".
               88  HR-SUSPENDED        VALUE "S".
               88  HR-CLOSED           VALUE "C".
           05  HR-NAME-CUT         PIC X.
       01  TRAILER-RECORD.
           05  FILLER              PIC X(6) VALUE "999999".
           05  FILLER              PIC X(12) VALUE "*TRAILER*".
           05  TR-COUNT            PIC 9(6).
           05  TR-HASH             PIC S9(11) SIGN IS TRAILING SEPARATE.
           05  FILLER              PIC X(10) VALUE SPACES.
       01  WS-BAL-EDIT             PIC ---,---,---,--9.
       PROCEDURE DIVISION.
       MAIN-PROCESS.
           OPEN INPUT CUST-IN
           IF WS-IN-STATUS NOT = "00"
               DISPLAY "REFORMAT: CUSTIN.DAT NOT FOUND, STATUS "
                   WS-IN-STATUS
               MOVE 12 TO RETURN-CODE
               STOP RUN
           END-IF
           OPEN OUTPUT CUST-OUT
           PERFORM UNTIL AT-EOF
               MOVE SPACES TO IN-REC
               READ CUST-IN
                   AT END
                       SET AT-EOF TO TRUE
                   NOT AT END
                       ADD 1 TO WS-LINE-NO
                       PERFORM CONVERT-RECORD
               END-READ
           END-PERFORM
           MOVE WS-WRITTEN TO TR-COUNT
           MOVE WS-HASH-TOTAL TO TR-HASH
           WRITE OUT-REC FROM TRAILER-RECORD
           CLOSE CUST-IN CUST-OUT
           DISPLAY "LINES READ     " WS-LINE-NO
           DISPLAY "COMMENTS       " WS-SKIPPED
           DISPLAY "WRITTEN        " WS-WRITTEN
           DISPLAY "REJECTED       " WS-REJECTED
           DISPLAY "NAMES CUT      " WS-TRUNCATED
           MOVE WS-HASH-TOTAL TO WS-BAL-EDIT
           DISPLAY "BALANCE TOTAL " WS-BAL-EDIT
           IF WS-REJECTED > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.

       CONVERT-RECORD.
           IF IN-REC (1:1) = "#"
               ADD 1 TO WS-SKIPPED
               EXIT PARAGRAPH
           END-IF
           MOVE "N" TO WS-REJECT-FLAG
           MOVE SPACES TO WS-SPLIT WS-REASON
           MOVE ZERO TO WS-FIELD-CNT
           UNSTRING IN-REC DELIMITED BY ","
               INTO F-ID F-NAME F-PREF F-POSTAL F-BAL F-STATUS F-EXTRA
               TALLYING IN WS-FIELD-CNT
           END-UNSTRING
           IF WS-FIELD-CNT NOT = 6
               MOVE "WRONG FIELD COUNT" TO WS-REASON
               SET REC-REJECTED TO TRUE
           END-IF
           IF NOT REC-REJECTED
               PERFORM EDIT-ID
           END-IF
           IF NOT REC-REJECTED
               PERFORM EDIT-NAME
           END-IF
           IF NOT REC-REJECTED
               PERFORM EDIT-PREFECTURE
           END-IF
           IF NOT REC-REJECTED
               PERFORM EDIT-POSTAL
           END-IF
           IF NOT REC-REJECTED
               PERFORM EDIT-BALANCE
           END-IF
           IF NOT REC-REJECTED
               PERFORM EDIT-STATUS
           END-IF
           IF REC-REJECTED
               ADD 1 TO WS-REJECTED
               DISPLAY "LINE " WS-LINE-NO " REJECTED - " WS-REASON
                   " [" IN-REC (1:24) "]"
           ELSE
               WRITE OUT-REC FROM HOST-RECORD
               ADD 1 TO WS-WRITTEN
               ADD HR-BALANCE TO WS-HASH-TOTAL
           END-IF.

       EDIT-ID.
           MOVE ZERO TO WS-LEN
           INSPECT F-ID TALLYING WS-LEN
               FOR CHARACTERS BEFORE INITIAL SPACE
           IF WS-LEN = 0 OR WS-LEN > 6
               MOVE "ID LENGTH" TO WS-REASON
               SET REC-REJECTED TO TRUE
           ELSE
               MOVE F-ID (1:WS-LEN) TO WS-ID-RJ
               INSPECT WS-ID-RJ REPLACING LEADING SPACE BY "0"
               IF WS-ID-RJ NUMERIC
                   MOVE WS-ID-RJ TO HR-ID
               ELSE
                   MOVE "ID NOT NUMERIC" TO WS-REASON
                   SET REC-REJECTED TO TRUE
               END-IF
           END-IF.

       EDIT-NAME.
           PERFORM VARYING WS-LEN FROM 24 BY -1 UNTIL WS-LEN = 0
               IF F-NAME (WS-LEN:1) NOT = SPACE
                   EXIT PERFORM
               END-IF
           END-PERFORM
           IF WS-LEN = 0
               MOVE "NAME MISSING" TO WS-REASON
               SET REC-REJECTED TO TRUE
           ELSE
               MOVE F-NAME TO HR-NAME
               IF WS-LEN > 12
                   MOVE "T" TO HR-NAME-CUT
                   ADD 1 TO WS-TRUNCATED
               ELSE
                   MOVE SPACE TO HR-NAME-CUT
               END-IF
           END-IF.

       EDIT-PREFECTURE.
           IF F-PREF (1:2) NOT NUMERIC OR F-PREF (3:2) NOT = SPACES
               MOVE "PREFECTURE CODE" TO WS-REASON
               SET REC-REJECTED TO TRUE
               EXIT PARAGRAPH
           END-IF
           MOVE F-PREF (1:2) TO WS-PREF-N
           EVALUATE WS-PREF-N
               WHEN 1
                   MOVE "HOKKAIDO" TO HR-REGION
               WHEN 2 THRU 7
                   MOVE "TOHOKU" TO HR-REGION
               WHEN 8 THRU 14
                   MOVE "KANTO" TO HR-REGION
               WHEN 15 THRU 23
                   MOVE "CHUBU" TO HR-REGION
               WHEN 24 THRU 30
                   MOVE "KINKI" TO HR-REGION
               WHEN 31 THRU 35
                   MOVE "CHUGOKU" TO HR-REGION
               WHEN 36 THRU 39
                   MOVE "SHIKOKU" TO HR-REGION
               WHEN 40 THRU 47
                   MOVE "KYUSHU" TO HR-REGION
               WHEN OTHER
                   MOVE "PREFECTURE RANGE" TO WS-REASON
                   SET REC-REJECTED TO TRUE
           END-EVALUATE.

       EDIT-POSTAL.
           MOVE ZERO TO WS-HYPHENS
           MOVE SPACES TO WS-POST-1 WS-POST-2
           INSPECT F-POSTAL TALLYING WS-HYPHENS FOR ALL "-"
           IF WS-HYPHENS = 0
               MOVE F-POSTAL (1:3) TO WS-POST-1
               MOVE F-POSTAL (4:5) TO WS-POST-2
           ELSE
               UNSTRING F-POSTAL DELIMITED BY "-"
                   INTO WS-POST-1 WS-POST-2
               END-UNSTRING
           END-IF
           IF WS-POST-1 (1:3) NUMERIC AND WS-POST-1 (4:2) = SPACES
              AND WS-POST-2 (1:4) NUMERIC AND WS-POST-2 (5:1) = SPACE
              AND WS-HYPHENS < 2 AND F-POSTAL (9:2) = SPACES
               MOVE SPACES TO HR-POSTAL
               STRING WS-POST-1 (1:3) "-" WS-POST-2 (1:4)
                   DELIMITED BY SIZE INTO HR-POSTAL
           ELSE
               MOVE "POSTAL CODE" TO WS-REASON
               SET REC-REJECTED TO TRUE
           END-IF.

       EDIT-BALANCE.
           MOVE ZERO TO WS-LEN
           INSPECT F-BAL TALLYING WS-LEN
               FOR CHARACTERS BEFORE INITIAL SPACE
           IF F-BAL (1:1) = "-"
               MOVE 2 TO WS-BAL-START
               SUBTRACT 1 FROM WS-LEN
           ELSE
               MOVE 1 TO WS-BAL-START
           END-IF
           IF WS-LEN = 0 OR WS-LEN > 9
               MOVE "BALANCE LENGTH" TO WS-REASON
               SET REC-REJECTED TO TRUE
               EXIT PARAGRAPH
           END-IF
           MOVE F-BAL (WS-BAL-START:WS-LEN) TO WS-BAL-RJ
           INSPECT WS-BAL-RJ REPLACING LEADING SPACE BY "0"
           IF WS-BAL-RJ NOT NUMERIC
               MOVE "BALANCE NOT NUMERIC" TO WS-REASON
               SET REC-REJECTED TO TRUE
           ELSE
               IF WS-BAL-START = 2
                   COMPUTE HR-BALANCE = ZERO - WS-BAL-UNSIGNED
               ELSE
                   MOVE WS-BAL-UNSIGNED TO HR-BALANCE
               END-IF
           END-IF.

       EDIT-STATUS.
           INSPECT F-STATUS CONVERTING "asc" TO "ASC"
           MOVE F-STATUS TO HR-STATUS
           IF F-STATUS (2:3) NOT = SPACES
              OR NOT (HR-ACTIVE OR HR-SUSPENDED OR HR-CLOSED)
               MOVE "STATUS CODE" TO WS-REASON
               SET REC-REJECTED TO TRUE
           ELSE
               IF HR-CLOSED AND HR-BALANCE NOT = ZERO
                   DISPLAY "LINE " WS-LINE-NO
                       " WARNING - CLOSED ACCOUNT WITH BALANCE"
               END-IF
           END-IF.
