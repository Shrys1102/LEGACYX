       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOOPPROC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IDX                      PIC 9(03) VALUE ZERO.
       01  WS-TOTAL                    PIC 9(06) VALUE ZERO.
       01  WS-STEP-COUNT               PIC 9(02) VALUE 5.
       PROCEDURE DIVISION.
       1000-RUN-LOOPS.
           PERFORM VARYING WS-IDX FROM 1 BY 1 UNTIL WS-IDX > 10
               ADD WS-IDX TO WS-TOTAL
           END-PERFORM
           PERFORM WS-STEP-COUNT TIMES
               ADD 2 TO WS-TOTAL
           END-PERFORM
           MOVE 1 TO WS-IDX
           PERFORM UNTIL WS-IDX > 3
               ADD 10 TO WS-TOTAL
               ADD 1 TO WS-IDX
           END-PERFORM
           DISPLAY "TOTAL=" WS-TOTAL
           STOP RUN.
