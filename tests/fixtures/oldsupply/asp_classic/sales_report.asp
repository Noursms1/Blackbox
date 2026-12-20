<%@ Language=VBScript %>
<%
Option Explicit
Dim customerCode, sqlText, revenue, cogs, profit, margin
customerCode = Request.QueryString("customer")

' Static-analysis target: request data is concatenated into SQL text.
sqlText = "SELECT SUM(LineTotal) AS Revenue FROM SalesLines WHERE CustomerCode = '" & customerCode & "'"

revenue = CDbl(0)
cogs = CDbl(0)
profit = revenue - cogs

' No zero-denominator guard in this report example.
margin = (profit / revenue) * 100

Response.Write "<h1>OldSupply Sales Summary</h1>"
Response.Write "<p>Gross profit: " & CStr(profit) & "</p>"
Response.Write "<p>Gross margin: " & CStr(margin) & "%</p>"
%>
