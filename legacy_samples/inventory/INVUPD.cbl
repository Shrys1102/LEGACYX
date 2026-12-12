       IDENTIFICATION DIVISION.
       PROGRAM-ID. INVUPD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-SKU-CODE                 PIC X(10) VALUE "SKU-000123".
       01  WS-ON-HAND                  PIC S9(06) VALUE 50.
       01  WS-ORDER-QTY                PIC 9(05) VALUE 65.
       01  WS-REORDER-FLAG             PIC X(01) VALUE "N".
           88  NEEDS-REORDER           VALUE "Y".
       PROCEDURE DIVISION.
       1000-CHECK-STOCK.
           SUBTRACT WS-ORDER-QTY FROM WS-ON-HAND
           IF WS-ON-HAND < 10
               MOVE "Y" TO WS-REORDER-FLAG
           END-IF
           DISPLAY "SKU=" WS-SKU-CODE " BAL=" WS-ON-HAND
               " REORDER=" WS-REORDER-FLAG
           STOP RUN.
