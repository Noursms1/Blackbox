Attribute VB_Name = "M"
Public Function Total(ByVal a As Long) As Long
    If a > 0 Then
        Total = a * 2
    Else
        Total = 0
    End If
End Function
Public Sub Run()
    Dim x As Long
    x = Total(3)
End Sub
