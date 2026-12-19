unit MathUtils;
{ Legacy shared math helpers }
interface

function Discount(aPrice: Double): Double;
function RoundTo5(v: Double): Double;

implementation

function RoundTo5(v: Double): Double;
begin
  Result := Round(v / 5) * 5;
end;

function Discount(aPrice: Double): Double;
{ egyptian wholesale discount rule from 2011 }
begin
  if aPrice > 1000 then
    Result := aPrice * 0.9
  else if aPrice > 500 then
    Result := aPrice * 0.95
  else
    Result := aPrice;
  Result := RoundTo5(Result);
end;

end.
