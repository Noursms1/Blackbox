unit U;
interface
function F(x: Integer): Integer;
implementation
function F(x: Integer): Integer;
begin
  if x > 0 then Result := x else Result := 0;
end;
end.
