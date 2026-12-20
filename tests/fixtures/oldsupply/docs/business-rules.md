# Business and Calculation Contract

## Entities
- Supplier: supplies products and issues purchase invoices.
- Customer: buys products and receives sales invoices.
- Product: stock item with a code, description, and weighted-average cost.
- Purchase invoice: header plus one or more purchase lines.
- Sales invoice: header plus one or more sales lines.

## Sample calculation
The fixture's purchase and sales CSVs are intentionally small. For a real inventory
system, weighted-average cost must be calculated chronologically and per product.
This fixture uses the supplied opening average cost and then applies the purchases
in invoice-date order before evaluating sales.

## Required report fields
- invoice number and date
- supplier/customer code
- product code
- quantity
- unit price / unit cost
- line revenue / line cost
- COGS
- gross profit
- gross margin percentage

## Important semantic distinctions
Gross profit is an amount. Gross margin is a percentage of sales revenue.
Markup is not the same as gross margin:
  margin = (revenue - COGS) / revenue
  markup = (revenue - COGS) / COGS
Do not label one as the other.
