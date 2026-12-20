Attribute VB_Name = "InvoiceEngine"
Option Explicit

Public Function LineRevenue(ByVal Qty As Double, ByVal UnitPrice As Currency) As Currency
    ' TODO: validate Qty >= 0 and UnitPrice >= 0.
    LineRevenue = CCur(Qty * UnitPrice)
End Function

Public Function GrossMargin(ByVal Revenue As Currency, ByVal COGS As Currency) As Double
    ' Legacy behavior: caller is expected to ensure Revenue is non-zero.
    GrossMargin = ((Revenue - COGS) / Revenue) * 100
End Function

Public Function BuildCustomerFilter(ByVal CustomerCode As String) As String
    ' Static-analysis target: string concatenation used to construct a SQL predicate.
    BuildCustomerFilter = "CustomerCode = '" & CustomerCode & "'"
End Function
