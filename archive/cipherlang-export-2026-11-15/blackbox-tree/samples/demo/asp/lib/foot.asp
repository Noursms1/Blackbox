<%
' Common footer included by intranet pages
Sub RenderFooter()
    Dim y
    y = Year(Now())
    Response.Write "<hr>intranet v2.1 " & y
End Sub
%>
