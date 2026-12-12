       IDENTIFICATION DIVISION.
       PROGRAM-ID. MULTIPARA.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-STAGE                    PIC 9(02) VALUE ZERO.
       01  WS-FLAG                     PIC X(01) VALUE "N".
       PROCEDURE DIVISION.
       MAIN-SECTION SECTION.
       1000-ENTRY.
           PERFORM 2000-STEP-A THRU 2200-STEP-EXIT
           PERFORM 3000-SUMMARY
           STOP RUN.
       PROCESSING-SECTION SECTION.
       2000-STEP-A.
           MOVE 1 TO WS-STAGE
           IF WS-FLAG = "Y"
               GO TO 2200-STEP-EXIT
           END-IF.
       2100-STEP-B.
           ADD 1 TO WS-STAGE.
       2200-STEP-EXIT.
           EXIT.
       3000-SUMMARY.
           DISPLAY "STAGE=" WS-STAGE.
