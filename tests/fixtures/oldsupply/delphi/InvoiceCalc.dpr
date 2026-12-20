program InvoiceCalc;
{$APPTYPE CONSOLE}
uses SysUtils, InvoiceUnit in 'InvoiceUnit.pas';
begin
  Writeln('OldSupply invoice calculation test');
  Writeln(FormatFloat('0.00', GrossProfit(1200.00, 760.00)));
end.
