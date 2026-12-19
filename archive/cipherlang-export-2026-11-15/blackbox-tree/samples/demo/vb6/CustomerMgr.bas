Attribute VB_Name = "CustomerMgr"
' Legacy customer CRUD used by the order entry screens
Option Explicit

Public gConnString As String

' load a customer, fallback to cache
Public Function LoadCustomer(ByVal strSQL As String) As Recordset
    Dim rs As Recordset
    Set rs = New Recordset
    If Len(gConnString) = 0 Then
        Call InitConn
    End If
    rs.Open strSQL, gConnString
    Set LoadCustomer = rs
End Function

Private Sub InitConn()
    gConnString = "Provider=SQLOLEDB;Data Source=LVSQL01"
    Call LogIt("conn opened")
End Sub

Private Sub LogIt(ByVal msg As String)
    Dim f As Integer
    f = FreeFile
    Open "C:\logs\cust.log" For Append As #f
    Print #f, msg
    Close #f
End Sub
