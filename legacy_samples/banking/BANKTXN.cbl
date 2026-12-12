       IDENTIFICATION DIVISION.
       PROGRAM-ID. BANKTXN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-ACCT-BALANCE             PIC S9(09)V99 VALUE 2500.00.
       01  WS-TXN-TYPE                 PIC X(01) VALUE "W".
           88  TXN-DEPOSIT             VALUE "D".
           88  TXN-WITHDRAWAL          VALUE "W".
       01  WS-TXN-AMOUNT               PIC 9(07)V99 VALUE 3000.00.
       01  WS-TXN-STATUS               PIC X(08) VALUE "PENDING".
       PROCEDURE DIVISION.
       1000-PROCESS-TXN.
           IF TXN-WITHDRAWAL
               IF WS-TXN-AMOUNT > WS-ACCT-BALANCE
                   MOVE "REJECTED" TO WS-TXN-STATUS
               ELSE
                   SUBTRACT WS-TXN-AMOUNT FROM WS-ACCT-BALANCE
                   MOVE "APPROVED" TO WS-TXN-STATUS
               END-IF
           ELSE
               IF TXN-DEPOSIT
                   ADD WS-TXN-AMOUNT TO WS-ACCT-BALANCE
                   MOVE "APPROVED" TO WS-TXN-STATUS
               END-IF
           END-IF
           DISPLAY WS-TXN-STATUS " BAL=" WS-ACCT-BALANCE
           STOP RUN.
