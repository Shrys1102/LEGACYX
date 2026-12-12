       IDENTIFICATION DIVISION.
       PROGRAM-ID. ARITH01.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-A                        PIC 9(04) VALUE 125.
       01  WS-B                        PIC 9(04) VALUE 25.
       01  WS-SUM                      PIC 9(05) VALUE ZERO.
       01  WS-DIFF                     PIC S9(05) VALUE ZERO.
       01  WS-PROD                     PIC 9(08) VALUE ZERO.
       01  WS-QUOT                     PIC 9(05)V99 VALUE ZERO.
       01  WS-REM                      PIC 9(04) VALUE ZERO.
       PROCEDURE DIVISION.
       1000-CALC.
           ADD WS-A TO WS-B GIVING WS-SUM
           SUBTRACT WS-B FROM WS-A GIVING WS-DIFF
           MULTIPLY WS-A BY WS-B GIVING WS-PROD
           DIVIDE WS-A BY WS-B GIVING WS-QUOT REMAINDER WS-REM
           COMPUTE WS-PROD = (WS-A + WS-B) * 2
           DISPLAY "SUM=" WS-SUM " QUOT=" WS-QUOT
           STOP RUN.
