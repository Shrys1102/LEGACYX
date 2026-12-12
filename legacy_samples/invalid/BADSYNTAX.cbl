       IDENTIFICATION DIVISION.
       PROGRAM-ID. BADSYNTAX.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-NUM                      PIC 9(04) VALUE 10.
       PROCEDURE DIVISION.
       1000-BROKEN.
           IF WS-NUM >
               MOVE 1 TO
           COMPUTE === BAD
           STOP RUN.
