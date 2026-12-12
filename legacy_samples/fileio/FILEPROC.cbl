       IDENTIFICATION DIVISION.
       PROGRAM-ID. FILEPROC.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT TRANS-FILE ASSIGN TO "TRANS.DAT"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT REPORT-FILE ASSIGN TO "REPORT.DAT"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  TRANS-FILE.
       01  TRANS-RECORD.
           05  TR-ACCOUNT              PIC X(08).
           05  TR-AMOUNT               PIC 9(06)V99.
       FD  REPORT-FILE.
       01  REPORT-RECORD               PIC X(40).
       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS              PIC X(02) VALUE "00".
       01  WS-EOF-FLAG                 PIC X(01) VALUE "N".
           88  END-OF-FILE             VALUE "Y".
       PROCEDURE DIVISION.
       1000-PROCESS-FILE.
           OPEN INPUT TRANS-FILE
           OPEN OUTPUT REPORT-FILE
           PERFORM UNTIL END-OF-FILE
               READ TRANS-FILE
                   AT END
                       MOVE "Y" TO WS-EOF-FLAG
                   NOT AT END
                       MOVE TR-ACCOUNT TO REPORT-RECORD
                       WRITE REPORT-RECORD
               END-READ
           END-PERFORM
           CLOSE TRANS-FILE
           CLOSE REPORT-FILE
           STOP RUN.
