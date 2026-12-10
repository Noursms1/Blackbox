<!-- #include file="database.asp" -->
<%
Set Connection = Server.CreateObject("ADODB.Connection")

If Request.QueryString("id") <> "" Then
    Sql = "SELECT * FROM Customers WHERE CustomerId = " & Request.QueryString("id")
End If
%>
