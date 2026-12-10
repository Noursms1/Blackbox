VERSION 5.00
Begin VB.Form Main
   Caption = "Legacy ERP"
End

Private Sub cmdCalculate_Click()
    Dim TotalAmount As Currency

    If txtAmount.Text <> "" Then
        TotalAmount = CCur(txtAmount.Text) * 1.14
    End If

    Set Connection = CreateObject("ADODB.Connection")
End Sub
