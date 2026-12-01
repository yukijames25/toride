       IDENTIFICATION DIVISION.
       PROGRAM-ID. ADDRFMT.
      *****************************************************************
      * CUSTOMER MAILING LABEL FORMATTER.  TEXT FIELDS MAY HOLD
      * SHIFT-JIS (CP932) DATA; ALL LENGTHS BELOW ARE BYTES.
      * CUST.DAT (MAX 100 BYTES PER LINE, COMMA SEPARATED):
      *   ID(5),NAME(20),ZIP(8),PREFECTURE(8),ADDRESS(30),TEL(13),
      *   CLASS(4: VIP / CO / STD OR BLANK)
      * LABELS.OUT: FOUR LINES PER ACCEPTED CUSTOMER.
      * STDOUT: ONE STATUS LINE PER RECORD AND A SUMMARY.
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT CUST-FILE ASSIGN TO "CUST.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-CUST-STATUS.
           SELECT LABEL-FILE ASSIGN TO "LABELS.OUT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-LABEL-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  CUST-FILE.
       01  CUST-REC             PIC X(100).
       FD  LABEL-FILE.
       01  LABEL-REC            PIC X(32).
       WORKING-STORAGE SECTION.
       01  WS-CUST-STATUS       PIC XX.
       01  WS-LABEL-STATUS      PIC XX.
       01  WS-EOF-SW            PIC X VALUE "N".
           88  CUST-EOF             VALUE "Y".
       01  WS-FIELDS.
           05  WS-ID            PIC X(5) JUSTIFIED RIGHT.
           05  WS-NAME          PIC X(20).
           05  WS-ZIP           PIC X(8).
           05  WS-PREF          PIC X(8).
           05  WS-ADDR          PIC X(30).
           05  WS-TEL           PIC X(13).
           05  WS-CLASS         PIC X(4).
       01  WS-FIELD-COUNT       PIC 99.
       01  WS-EXTRA-SW          PIC X.
           88  EXTRA-DATA           VALUE "Y".
       01  WS-CORP-CODE         PIC X(2) VALUE "CO".
       01  WS-ZIP7              PIC X(7).
       01  WS-NAME-LEN          PIC 99.
       01  WS-DIGITS            PIC 99.
       01  WS-UPTR              PIC 9(3).
       01  WS-PTR               PIC 99.
       01  WS-MARK              PIC X.
       01  WS-NOTE              PIC X(24).
       01  WS-LABEL-NAME        PIC X(14).
       01  WS-REC-NO            PIC 9(4) VALUE 0.
       01  WS-LABELS            PIC 9(4) VALUE 0.
       01  WS-REJECTS           PIC 9(4) VALUE 0.
       PROCEDURE DIVISION.
       0000-MAIN.
           OPEN INPUT CUST-FILE
           IF WS-CUST-STATUS NOT = "00"
               DISPLAY "CANNOT OPEN CUST.DAT STATUS " WS-CUST-STATUS
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           OPEN OUTPUT LABEL-FILE
           PERFORM UNTIL CUST-EOF
               READ CUST-FILE
                   AT END SET CUST-EOF TO TRUE
                   NOT AT END PERFORM 2000-CUSTOMER THRU 2999-EXIT
               END-READ
           END-PERFORM
           CLOSE CUST-FILE LABEL-FILE
           DISPLAY "RECORDS " WS-REC-NO " LABELS " WS-LABELS
                   " REJECTED " WS-REJECTS
           IF WS-REJECTS > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       2000-CUSTOMER.
           ADD 1 TO WS-REC-NO
           MOVE SPACES TO WS-FIELDS WS-NOTE
           MOVE ZERO TO WS-FIELD-COUNT
           MOVE "N" TO WS-EXTRA-SW
           MOVE 1 TO WS-UPTR
           UNSTRING CUST-REC DELIMITED BY ","
               INTO WS-ID WS-NAME WS-ZIP WS-PREF WS-ADDR WS-TEL
                    WS-CLASS
               WITH POINTER WS-UPTR
               TALLYING IN WS-FIELD-COUNT
           END-UNSTRING
      *    POINTER STILL INSIDE THE RECORD: AN 8TH FIELD WAS PRESENT.
           IF WS-UPTR <= 100
               SET EXTRA-DATA TO TRUE
           END-IF
           IF WS-FIELD-COUNT < 6
               DISPLAY WS-REC-NO " REJECTED: ONLY " WS-FIELD-COUNT
                       " FIELDS"
               ADD 1 TO WS-REJECTS
               GO TO 2999-EXIT
           END-IF
           INSPECT WS-ID REPLACING LEADING SPACE BY "0"
           IF WS-ID IS NOT NUMERIC
               DISPLAY WS-REC-NO " REJECTED: BAD ID [" WS-ID "]"
               ADD 1 TO WS-REJECTS
               GO TO 2999-EXIT
           END-IF.
       2100-ZIP.
           IF WS-ZIP (4:1) = "-"
               MOVE WS-ZIP (1:3) TO WS-ZIP7 (1:3)
               MOVE WS-ZIP (5:4) TO WS-ZIP7 (4:4)
           ELSE
               MOVE WS-ZIP TO WS-ZIP7
               IF WS-ZIP (8:1) NOT = SPACE
                   MOVE "BAD" TO WS-ZIP7
               END-IF
           END-IF
           IF WS-ZIP7 IS NOT NUMERIC
               DISPLAY WS-REC-NO " REJECTED: BAD ZIP [" WS-ZIP "]"
               ADD 1 TO WS-REJECTS
               GO TO 2999-EXIT
           END-IF.
       2200-NAME.
           PERFORM VARYING WS-NAME-LEN FROM 20 BY -1
                   UNTIL WS-NAME-LEN = 0
                      OR WS-NAME (WS-NAME-LEN:1) NOT = SPACE
               CONTINUE
           END-PERFORM
           IF WS-NAME-LEN = 0
               DISPLAY WS-REC-NO " REJECTED: NO NAME"
               ADD 1 TO WS-REJECTS
               GO TO 2999-EXIT
           END-IF
      *    20 BYTES INTO 14: A DOUBLE-BYTE CHARACTER MAY BE CUT IN TWO.
           MOVE WS-NAME TO WS-LABEL-NAME
           IF WS-NAME-LEN > 14
               MOVE "NAME CUT" TO WS-NOTE
           END-IF.
       2300-CLASS-AND-TEL.
           INSPECT WS-CLASS CONVERTING "abcdefghijklmnopqrstuvwxyz"
                                    TO "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
           MOVE SPACE TO WS-MARK
           IF WS-CLASS = "VIP"
               MOVE "*" TO WS-MARK
           END-IF
           INSPECT WS-TEL REPLACING ALL "(" BY SPACE ALL ")" BY "-"
           MOVE ZERO TO WS-DIGITS
           INSPECT WS-TEL TALLYING WS-DIGITS
               FOR ALL "0" ALL "1" ALL "2" ALL "3" ALL "4"
                   ALL "5" ALL "6" ALL "7" ALL "8" ALL "9"
           IF WS-DIGITS < 10 OR WS-DIGITS > 11
               MOVE "NO TEL" TO WS-TEL
           END-IF.
       2400-WRITE-LABEL.
           MOVE SPACES TO LABEL-REC
           STRING WS-MARK WS-ID " " WS-ZIP7 (1:3) "-" WS-ZIP7 (4:4)
                  "  " WS-TEL DELIMITED BY SIZE INTO LABEL-REC
           WRITE LABEL-REC
           MOVE SPACES TO LABEL-REC
           MOVE 1 TO WS-PTR
           STRING WS-PREF DELIMITED BY SPACE
                  " "     DELIMITED BY SIZE
                  WS-ADDR DELIMITED BY "  "
               INTO LABEL-REC WITH POINTER WS-PTR
               ON OVERFLOW MOVE "ADDRESS CUT" TO WS-NOTE (10:11)
           END-STRING
           WRITE LABEL-REC
           MOVE SPACES TO LABEL-REC
           IF WS-CLASS = WS-CORP-CODE
               STRING WS-LABEL-NAME DELIMITED BY "  "
                      " ONCHU" DELIMITED BY SIZE INTO LABEL-REC
           ELSE
               STRING WS-LABEL-NAME DELIMITED BY "  "
                      " SAMA" DELIMITED BY SIZE INTO LABEL-REC
           END-IF
           WRITE LABEL-REC
           MOVE ALL "-" TO LABEL-REC
           WRITE LABEL-REC
           ADD 1 TO WS-LABELS
           IF EXTRA-DATA
               MOVE "+" TO WS-MARK
           END-IF
           DISPLAY WS-REC-NO " OK " WS-ID WS-MARK " NAME BYTES "
                   WS-NAME-LEN " ADDR END " WS-PTR " " WS-NOTE.
       2999-EXIT.
           EXIT.
