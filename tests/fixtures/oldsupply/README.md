# OldSupply Invoicing & Profit — Legacy Multi-Language Test Project

Synthetic, offline test fixture for BLACKBOX. It models a small wholesale supply company
that records purchase invoices and sales invoices, calculates stock cost, gross profit,
and gross margin, and produces a monthly summary.

## Legacy languages included
1. Visual Basic 6 (VB6)
2. COBOL / Mainframe
3. Delphi / Object Pascal
4. Fortran
5. FoxPro / Visual FoxPro
6. ASP Classic / VBScript

Each language folder contains a small source implementation of the same business rules.
These are independent representative implementations, not one application that links
all six runtimes together.

## Business rules
- Purchase line gross cost = quantity × unit purchase cost.
- Sales line revenue = quantity × unit selling price.
- Cost of goods sold (COGS) = quantity sold × weighted-average unit cost.
- Gross profit = sales revenue − COGS.
- Gross margin % = gross profit ÷ sales revenue × 100.
- If sales revenue is zero, margin is reported as undefined, not zero.
- Returns, taxes, discounts, freight, and inventory adjustments are deliberately
  outside this fixture's basic calculation contract.

## Test data
`data/purchases.csv` and `data/sales.csv` contain synthetic invoices.
`tests/expected-results.json` contains expected totals for the sample data.
No real company, person, server, account, or credential is represented.

## BLACKBOX testing notes
The source intentionally contains documented analysis targets, including:
- inconsistent numeric rounding between modules,
- weak input validation,
- an unsafe SQL string construction example,
- a hard-coded demo connection string using clearly fake values,
- missing zero-denominator handling in one legacy implementation,
- weak error handling and implicit date parsing.

These are inert source-code examples. No network connection is made and no database
is required. Do not treat every target as a confirmed exploitable vulnerability:
BLACKBOX should report only what its evidence supports.

## Run safety
This archive is source-only. It does not include executables, installers, macros,
or active database connections. Review source statically; do not run the ASP page
against a live web server or connect it to a real database.
