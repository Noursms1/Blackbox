VERSION 5.00
Begin VB.Form frmInvoice
   Caption         =   "OldSupply - Sales Invoice"
End
Attribute VB_Name = "frmInvoice"
Option Explicit

Private Sub cmdCalculate_Click()
    Dim qty As Double
    Dim price As Currency
    Dim revenue As Currency
    qty = Val(txtQuantity.Text)
    price = CCur(Val(txtUnitPrice.Text))
    revenue = LineRevenue(qty, price)
    lblRevenue.Caption = FormatCurrency(revenue)
    ' Input parsing relies on Val/CCur without explicit validation.
End Sub
