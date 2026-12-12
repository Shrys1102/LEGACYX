       IDENTIFICATION DIVISION.
       PROGRAM-ID. NESTEDIF.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-CUSTOMER-TIER            PIC X(01) VALUE "G".
           88  TIER-GOLD               VALUE "G".
           88  TIER-SILVER             VALUE "S".
       01  WS-ORDER-AMT                PIC 9(06)V99 VALUE 1500.00.
       01  WS-IS-ACTIVE                PIC X(01) VALUE "Y".
           88  ACTIVE-ACCOUNT          VALUE "Y".
       01  WS-DISCOUNT-RATE            PIC 9(01)V99 VALUE ZERO.
       PROCEDURE DIVISION.
       1000-COMPUTE-DISCOUNT.
           IF ACTIVE-ACCOUNT
               IF TIER-GOLD
                   IF WS-ORDER-AMT > 1000.00
                       MOVE 0.15 TO WS-DISCOUNT-RATE
                   ELSE
                       MOVE 0.10 TO WS-DISCOUNT-RATE
                   END-IF
               ELSE
                   IF TIER-SILVER
                       MOVE 0.05 TO WS-DISCOUNT-RATE
                   ELSE
                       MOVE 0.02 TO WS-DISCOUNT-RATE
                   END-IF
               END-IF
           ELSE
               MOVE ZERO TO WS-DISCOUNT-RATE
           END-IF
           DISPLAY "RATE=" WS-DISCOUNT-RATE
           STOP RUN.
