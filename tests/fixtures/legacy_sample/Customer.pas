unit Customer;

interface

uses
  Windows, SysUtils, Classes, DB, ADODB;

type
  TCustomerService = class
  public
    function CalculateDiscount(Amount: Currency): Currency;
  end;

implementation

function TCustomerService.CalculateDiscount(Amount: Currency): Currency;
begin
  if Amount > 1000 then
    Result := Amount * 0.10
  else
    Result := 0;
end;

end.
