       IDENTIFICATION DIVISION.
       PROGRAM-ID. EVALBR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-GRADE                    PIC X(01) VALUE "B".
       01  WS-SCORE                    PIC 9(03) VALUE 84.
       01  WS-BONUS                    PIC 9(04)V99 VALUE ZERO.
       PROCEDURE DIVISION.
       1000-EVALUATE-BRANCH.
           EVALUATE WS-GRADE
               WHEN "A"
                   MOVE 500.00 TO WS-BONUS
               WHEN "B"
                   MOVE 250.00 TO WS-BONUS
               WHEN "C"
                   MOVE 100.00 TO WS-BONUS
               WHEN OTHER
                   MOVE ZERO TO WS-BONUS
           END-EVALUATE
           IF WS-SCORE >= 90
               ADD 100.00 TO WS-BONUS
           ELSE
               ADD 25.00 TO WS-BONUS
           END-IF
           DISPLAY "BONUS=" WS-BONUS
           STOP RUN.
