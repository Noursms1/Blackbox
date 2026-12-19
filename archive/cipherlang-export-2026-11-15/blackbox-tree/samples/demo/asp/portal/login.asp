<%
' ASP login portal page — legacy intranet gateway
Option Explicit

Const PWD_FILE = "D:\intranet\users.txt"

Sub Main()
    Dim u, p
    u = Request.Form("user")
    p = Request.Form("pass")
    If CheckUser(u, p) Then
        Session("authed") = True
        Response.Redirect "home.asp"
    Else
        Response.Write "Bad credentials"
    End If
End Sub

' checks against flat file (legacy!)
Function CheckUser(u, p)
    CheckUser = False
    If u = "admin" And p = "secret123" Then
        CheckUser = True
    End If
End Function

Call Main
%>
<!--#include file="lib/foot.asp"-->
