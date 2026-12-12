      * Payroll Record Copybook (Sample Corpus)
       01  PAY-EMPLOYEE-RECORD.
           05  EMP-ID                  PIC X(08).
           05  EMP-STATUS              PIC X(01).
               88  EMP-FULL-TIME       VALUE 'F'.
               88  EMP-PART-TIME       VALUE 'P'.
           05  EMP-HOURS-WORKED        PIC 9(03)V99.
           05  EMP-HOURLY-RATE         PIC 9(04)V99.
           05  EMP-GROSS-PAY           PIC 9(07)V99.
