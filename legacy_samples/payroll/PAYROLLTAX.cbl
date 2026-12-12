       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLLTAX.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-SALARY                   PIC 9(07)V99 VALUE 60000.00.
       01  WS-TAX                      PIC 9(07)V99 VALUE ZERO.
       01  WS-NET-PAY                  PIC 9(07)V99 VALUE ZERO.
       01  WS-BONUS                    PIC 9(05)V99 VALUE ZERO.
       PROCEDURE DIVISION.
       1000-CALC-PAYROLL.
           COMPUTE WS-TAX = WS-SALARY * 0.18
           COMPUTE WS-NET-PAY = WS-SALARY - WS-TAX
           IF WS-SALARY > 50000
               MOVE 1000 TO WS-BONUS
           ELSE
               MOVE 500 TO WS-BONUS
           END-IF
           ADD WS-BONUS TO WS-NET-PAY
           DISPLAY "NET=" WS-NET-PAY
           STOP RUN.
