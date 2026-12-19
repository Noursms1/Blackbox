      IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL.
      * Legacy payroll batch controlled by legacy HR rules
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-EMP-COUNT    PIC 9(4) VALUE 0.
       01  WS-GROSS        PIC 9(7)V99 VALUE 0.
       01  WS-TAX          PIC 9(5)V99 VALUE 0.
      * copybook: shared record layout
       COPY EMPREC.
       PROCEDURE DIVISION.
       MAIN-PARA SECTION.
      * iterate employees from tape file
           PERFORM UNTIL WS-EMP-COUNT > 500
              PERFORM CALC-GROSS
              IF WS-GROSS > 10000
                 PERFORM CALC-TAX
              ELSE
                 MOVE 0 TO WS-TAX
              END-IF
              ADD 1 TO WS-EMP-COUNT
           END-PERFORM.
           STOP RUN.
       CALC-GROSS SECTION.
           COMPUTE WS-GROSS = WS-GROSS + 2500.0.
       CALC-TAX SECTION.
      * Egyptian payroll tax approximation (legacy rule)
           COMPUTE WS-TAX = WS-GROSS * 0.15.
