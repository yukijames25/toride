       IDENTIFICATION DIVISION.
       PROGRAM-ID. INVUPD.
      *****************************************************************
      * INVENTORY MASTER UPDATE FROM A TRANSACTION FILE.
      * MASTER.DAT : COL 1-6 ITEM, 7-18 DESCRIPTION, 19-23 QTY,
      *              24-27 REORDER POINT            (MAX 20 ITEMS)
      * TRANS.DAT  : COL 1 TYPE, 2-7 ITEM, THEN BY TYPE
      *   R/I/A    : COL 8 SIGN (+,- OR BLANK), 9-13 QUANTITY
      *   N        : COL 8-19 DESCRIPTION, 20-24 QTY, 25-28 REORDER
      *   D        : NOTHING MORE (ITEM MUST HAVE ZERO STOCK)
      * NEWMAST.DAT: UPDATED MASTER.  STDOUT: LOG AND REORDER LIST.
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT MASTER-FILE ASSIGN TO "MASTER.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-MAST-STATUS.
           SELECT TRANS-FILE ASSIGN TO "TRANS.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-TRAN-STATUS.
           SELECT NEW-FILE ASSIGN TO "NEWMAST.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-NEW-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  MASTER-FILE.
       01  MASTER-REC.
           05  MR-ITEM          PIC X(6).
           05  MR-DESC          PIC X(12).
           05  MR-QTY-X         PIC X(5).
           05  MR-REORD-X       PIC X(4).
       FD  TRANS-FILE.
       01  TRANS-REC.
           05  TR-TYPE          PIC X.
           05  TR-ITEM          PIC X(6).
           05  TR-DATA          PIC X(21).
           05  TR-QTY-DATA REDEFINES TR-DATA.
               10  TR-SIGN      PIC X.
               10  TR-QTY-X     PIC X(5).
               10  TR-QTY REDEFINES TR-QTY-X PIC 9(5).
               10  FILLER       PIC X(15).
           05  TR-NEW-DATA REDEFINES TR-DATA.
               10  TR-DESC      PIC X(12).
               10  TR-NEW-QTY   PIC X(5).
               10  TR-NEW-REORD PIC X(4).
       FD  NEW-FILE.
       01  NEW-REC              PIC X(27).
       WORKING-STORAGE SECTION.
       01  WS-MAST-STATUS       PIC XX.
       01  WS-TRAN-STATUS       PIC XX.
       01  WS-NEW-STATUS        PIC XX.
       01  WS-EOF-SW            PIC X VALUE "N".
           88  AT-EOF               VALUE "Y".
       01  WS-ITEM-TABLE.
           05  WS-ITEM-ENTRY OCCURS 20 TIMES.
               10  TB-ITEM      PIC X(6).
               10  TB-DESC      PIC X(12).
               10  TB-QTY       PIC 9(5).
               10  TB-REORD     PIC 9(4).
               10  TB-STATUS    PIC X.
                   88  TB-DELETED   VALUE "D".
       01  WS-ITEM-COUNT        PIC 99 VALUE 0.
       01  WS-I                 PIC 99.
       01  WS-FOUND             PIC 99.
       01  WS-SKIP-ITEM         PIC X(4) VALUE "TEST".
       01  WS-DELTA             PIC S9(5).
       01  WS-NEW-QTY           PIC S9(6).
       01  WS-TRAN-COUNT        PIC 9(4) VALUE 0.
       01  WS-REJECTS           PIC 9(4) VALUE 0.
       01  WS-UNITS-MOVED       PIC 9(5) VALUE 0.
       01  ED-DELTA             PIC +ZZ,ZZ9.
       01  ED-QTY               PIC ZZ,ZZ9.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-LOAD-MASTER
           OPEN INPUT TRANS-FILE
           IF WS-TRAN-STATUS NOT = "00"
               DISPLAY "NO TRANS.DAT - MASTER COPIED UNCHANGED"
           ELSE
               MOVE "N" TO WS-EOF-SW
               PERFORM UNTIL AT-EOF
                   READ TRANS-FILE
                       AT END SET AT-EOF TO TRUE
                       NOT AT END PERFORM 2000-APPLY-TRANS
                   END-READ
               END-PERFORM
               CLOSE TRANS-FILE
           END-IF
           PERFORM 5000-WRITE-MASTER
           DISPLAY "TRANSACTIONS " WS-TRAN-COUNT " REJECTED "
                   WS-REJECTS " UNITS MOVED " WS-UNITS-MOVED
           IF WS-REJECTS > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       1000-LOAD-MASTER.
           OPEN INPUT MASTER-FILE
           IF WS-MAST-STATUS NOT = "00"
               DISPLAY "CANNOT OPEN MASTER.DAT STATUS " WS-MAST-STATUS
               MOVE 8 TO RETURN-CODE
               STOP RUN
           END-IF
           PERFORM UNTIL AT-EOF
               READ MASTER-FILE
                   AT END SET AT-EOF TO TRUE
                   NOT AT END PERFORM 1100-STORE-MASTER
               END-READ
           END-PERFORM
           CLOSE MASTER-FILE.
       1100-STORE-MASTER.
           IF MR-QTY-X IS NOT NUMERIC OR MR-REORD-X IS NOT NUMERIC
               DISPLAY "MASTER " MR-ITEM " IGNORED: NOT NUMERIC"
           ELSE
               IF WS-ITEM-COUNT >= 20
                   DISPLAY "MASTER " MR-ITEM " IGNORED: TABLE FULL"
               ELSE
                   ADD 1 TO WS-ITEM-COUNT
                   MOVE MR-ITEM TO TB-ITEM (WS-ITEM-COUNT)
                   MOVE MR-DESC TO TB-DESC (WS-ITEM-COUNT)
                   MOVE MR-QTY-X TO TB-QTY (WS-ITEM-COUNT)
                   MOVE MR-REORD-X TO TB-REORD (WS-ITEM-COUNT)
                   MOVE SPACE TO TB-STATUS (WS-ITEM-COUNT)
               END-IF
           END-IF.
       2000-APPLY-TRANS.
           ADD 1 TO WS-TRAN-COUNT
      *    A 6-BYTE ITEM IS COMPARED WITH A 4-BYTE FIELD: THE SHORTER
      *    OPERAND IS PADDED WITH SPACES, SO ONLY "TEST  " MATCHES.
           IF TR-ITEM = WS-SKIP-ITEM
               DISPLAY "TRANS " WS-TRAN-COUNT " TEST RECORD SKIPPED"
           ELSE
               PERFORM 2100-FIND-ITEM
               EVALUATE TR-TYPE ALSO WS-FOUND
                   WHEN "N" ALSO 0
                       PERFORM 3000-NEW-ITEM
                   WHEN "N" ALSO ANY
                       DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                               " REJECTED: ALREADY EXISTS"
                       ADD 1 TO WS-REJECTS
                   WHEN "R" ALSO 1 THRU 20
                   WHEN "I" ALSO 1 THRU 20
                   WHEN "A" ALSO 1 THRU 20
                       PERFORM 4000-QUANTITY
                   WHEN "D" ALSO 1 THRU 20
                       PERFORM 4500-DELETE
                   WHEN "R" ALSO 0
                   WHEN "I" ALSO 0
                   WHEN "A" ALSO 0
                   WHEN "D" ALSO 0
                       DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                               " REJECTED: UNKNOWN ITEM"
                       ADD 1 TO WS-REJECTS
                   WHEN OTHER
                       DISPLAY "TRANS " WS-TRAN-COUNT
                               " REJECTED: BAD TYPE [" TR-TYPE "]"
                       ADD 1 TO WS-REJECTS
               END-EVALUATE
           END-IF.
       2100-FIND-ITEM.
           MOVE 0 TO WS-FOUND
           PERFORM VARYING WS-I FROM 1 BY 1
                   UNTIL WS-I > WS-ITEM-COUNT OR WS-FOUND > 0
               IF TB-ITEM (WS-I) = TR-ITEM AND NOT TB-DELETED (WS-I)
                   MOVE WS-I TO WS-FOUND
               END-IF
           END-PERFORM.
       3000-NEW-ITEM.
           IF TR-NEW-QTY IS NOT NUMERIC
              OR TR-NEW-REORD IS NOT NUMERIC OR WS-ITEM-COUNT >= 20
               DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                       " REJECTED: BAD NEW ITEM OR TABLE FULL"
               ADD 1 TO WS-REJECTS
           ELSE
               ADD 1 TO WS-ITEM-COUNT
               MOVE TR-ITEM TO TB-ITEM (WS-ITEM-COUNT)
               MOVE TR-DESC TO TB-DESC (WS-ITEM-COUNT)
               MOVE TR-NEW-QTY TO TB-QTY (WS-ITEM-COUNT)
               MOVE TR-NEW-REORD TO TB-REORD (WS-ITEM-COUNT)
               MOVE SPACE TO TB-STATUS (WS-ITEM-COUNT)
               DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM " ADDED"
           END-IF.
       4000-QUANTITY.
           IF TR-QTY-X IS NOT NUMERIC
              OR NOT (TR-SIGN = "+" OR "-" OR " ")
               DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                       " REJECTED: BAD QUANTITY"
               ADD 1 TO WS-REJECTS
           ELSE
               MOVE TR-QTY TO WS-DELTA
               IF TR-TYPE = "I" OR (TR-TYPE = "A" AND TR-SIGN = "-")
                   MULTIPLY -1 BY WS-DELTA
               END-IF
               COMPUTE WS-NEW-QTY = TB-QTY (WS-FOUND) + WS-DELTA
               MOVE WS-DELTA TO ED-DELTA
               IF WS-NEW-QTY < 0
                   DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                       " REJECTED: INSUFFICIENT STOCK " WS-NEW-QTY
                   ADD 1 TO WS-REJECTS
               ELSE
                   IF WS-NEW-QTY > 99999
                       DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                           " REJECTED: QUANTITY OVERFLOW"
                       ADD 1 TO WS-REJECTS
                   ELSE
                       MOVE WS-NEW-QTY TO TB-QTY (WS-FOUND)
                       MOVE TB-QTY (WS-FOUND) TO ED-QTY
                       DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                           " " TR-TYPE " " ED-DELTA " ON HAND " ED-QTY
      *                NO SIZE ERROR: COUNTER WRAPS PAST 99999.
                       ADD TR-QTY TO WS-UNITS-MOVED
                   END-IF
               END-IF
           END-IF.
       4500-DELETE.
           IF TB-QTY (WS-FOUND) NOT = ZERO
               DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM
                       " REJECTED: STOCK NOT ZERO"
               ADD 1 TO WS-REJECTS
           ELSE
               SET TB-DELETED (WS-FOUND) TO TRUE
               DISPLAY "TRANS " WS-TRAN-COUNT " " TR-ITEM " DELETED"
           END-IF.
       5000-WRITE-MASTER.
           OPEN OUTPUT NEW-FILE
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > WS-ITEM-COUNT
               IF NOT TB-DELETED (WS-I)
      *            GROUP MOVE: THE FIRST 27 BYTES OF THE TABLE ENTRY
      *            (ITEM, DESCRIPTION, QTY, REORDER) ARE COPIED AS-IS.
                   MOVE WS-ITEM-ENTRY (WS-I) TO NEW-REC
                   WRITE NEW-REC
                   IF TB-QTY (WS-I) < TB-REORD (WS-I)
                       MOVE TB-QTY (WS-I) TO ED-QTY
                       DISPLAY "REORDER " TB-ITEM (WS-I) " "
                               TB-DESC (WS-I) " ON HAND " ED-QTY
                   END-IF
               END-IF
           END-PERFORM
           CLOSE NEW-FILE.
