unit OrderUnit;
{ legacy order entry backend for trading company }
interface

uses
  MathUtils, SysUtils;

type
  TOrder = record
    Qty: Integer;
    Price: Double;
  end;

procedure Process(aOrder: TOrder);

implementation

procedure CalcTotals(var aOrder: TOrder; aCount: Integer);
var
  i: Integer;
begin
  for i := 1 to aCount do
  begin
    aOrder.Price := Discount(aOrder.Price);
    if aOrder.Qty > 100 then
      aOrder.Price := aOrder.Price * 0.99;
  end;
end;

procedure Process(aOrder: TOrder);
begin
  CalcTotals(aOrder, 1);
  Writeln('total=', aOrder.Price:0:2);
end;

end.
