       IDENTIFICATION DIVISION.
       PROGRAM-ID. DECPREC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-RAW-DATE                 PIC X(08) VALUE "20261203".
       01  WS-DATE-PARTS REDEFINES WS-RAW-DATE.
           05  WS-YEAR                 PIC 9(04).
           05  WS-MONTH                PIC 9(02).
           05  WS-DAY                  PIC 9(02).
       66  WS-YEAR-MONTH               RENAMES WS-YEAR THRU WS-MONTH.
       01  WS-LEDGER-BALANCE           PIC S9(07)V99 COMP-3 VALUE -1234.56.
       01  WS-COUNTER                  PIC 9(04) COMP VALUE ZERO.
       01  WS-ITEMS-TABLE.
           05  WS-ITEM-ENTRY OCCURS 5 TIMES INDEXED BY WS-TBL-IDX.
               10  WS-ITEM-CODE        PIC X(04).
               10  WS-ITEM-PRICE       PIC 9(05)V99.
       01  WS-FULL-TEXT                PIC X(30) VALUE SPACES.
       01  WS-FIRST-NAME               PIC X(10) VALUE "ADA".
       01  WS-LAST-NAME                PIC X(10) VALUE "LOVELACE".
       01  WS-TALLY-CNT                PIC 9(02) VALUE ZERO.
       01  WS-PTR                      PIC 9(02) VALUE 1.
       PROCEDURE DIVISION.
       1000-ADVANCED-OPS.
           INITIALIZE WS-ITEMS-TABLE
           STRING WS-FIRST-NAME DELIMITED BY SPACE
                  " " DELIMITED BY SIZE
                  WS-LAST-NAME DELIMITED BY SPACE
                  INTO WS-FULL-TEXT
                  WITH POINTER WS-PTR
           END-STRING
           INSPECT WS-FULL-TEXT TALLYING WS-TALLY-CNT FOR ALL "A"
           SET WS-TBL-IDX TO 1
           SEARCH WS-ITEM-ENTRY
               AT END MOVE ZERO TO WS-COUNTER
               WHEN WS-ITEM-CODE (WS-TBL-IDX) = "ABCD"
                   MOVE 1 TO WS-COUNTER
           END-SEARCH
           CALL "AUDITLOG" USING WS-LEDGER-BALANCE
           DISPLAY "BAL=" WS-LEDGER-BALANCE
           STOP RUN.
