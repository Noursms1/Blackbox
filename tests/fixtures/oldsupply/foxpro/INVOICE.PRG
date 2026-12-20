* OldSupply Visual FoxPro invoice summary
CLEAR
LOCAL lnQty, lnPrice, lnRevenue, lnCOGS, lnProfit, lnMargin
lnQty = 20
lnPrice = 21.00
lnRevenue = ROUND(lnQty * lnPrice, 2)
lnCOGS = 253.33
lnProfit = lnRevenue - lnCOGS
IF lnRevenue <> 0
    lnMargin = (lnProfit / lnRevenue) * 100
ELSE
    lnMargin = .NULL.
ENDIF
? "Revenue:", lnRevenue
? "Gross profit:", lnProfit
? "Gross margin %:", lnMargin

* Legacy data access pattern retained as a static-analysis target.
lcCustomer = ALLTRIM(INPUTBOX("Customer code"))
lcFilter = "CustomerCode = '" + lcCustomer + "'"
