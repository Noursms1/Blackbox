# BLACKBOX Test Plan

## Static-analysis objectives
1. Identify each language correctly.
2. Extract invoice, purchase, sales, stock, and margin-related procedures.
3. Trace data from CSV/form/request input to calculations and output.
4. Identify the unsafe SQL construction in the ASP Classic sample.
5. Distinguish fake demo configuration strings from verified live credentials.
6. Detect missing validation and zero-denominator handling where supported.
7. Preserve file/line evidence and claim strength.
8. Do not infer runtime reachability or exploitability from syntax alone.

## Expected language routing
- `.bas`, `.frm`: Visual Basic 6
- `.cbl`: COBOL
- `.pas`, `.dpr`: Delphi / Object Pascal
- `.f90`: Fortran
- `.prg`: FoxPro / Visual FoxPro
- `.asp`, `.inc`: ASP Classic / VBScript

## Ground-truth cautions
The `expected-findings.csv` file lists intended review targets, not mandatory findings.
A finding is valid only when BLACKBOX supplies source evidence and a defensible claim.
