unit InvoiceUnit;
interface
function GrossProfit(const Revenue, COGS: Currency): Currency;
function MarginPercent(const Revenue, COGS: Currency): Double;
implementation
function GrossProfit(const Revenue, COGS: Currency): Currency;
begin
  Result := Revenue - COGS;
end;

function MarginPercent(const Revenue, COGS: Currency): Double;
begin
  // Missing zero-denominator guard is an intentional review target.
  Result := ((Revenue - COGS) / Revenue) * 100;
end;
end.
